"""
Identidade White-Label do Escritório de Arquitetura & Dados da Obra.
Persiste automaticamente dentro de `cfg_global["escritorio"]` (Neon DB e .bim.json)
e alimenta todos os PDFs (Memorial Descritivo, Projeto Legal, Caderno A3), planilhas XLSX e cabeçalho do app.
"""

import base64
import html
import io

ESCRITORIO_PADRAO = {
    "nome_escritorio": "Studio Arquitetura & Engenharia BIM",
    "responsavel": "Arq. Responsável Técnico",
    "registro_cau": "CAU/RJ A000000-0",
    "cliente": "Cliente Residencial",
    "obra": "Projeto Arquitetônico Executivo",
    "endereco_obra": "Itaipuaçu, Maricá — RJ",
    "telefone": "(21) 99999-0000",
    "email": "contato@escritorioarq.com.br",
    "site": "www.escritorioarq.com.br",
    "cor_primaria": "#1e3a5f",
    "cor_destaque": "#0284c7",
    "revisao_atual": "R00",
    "fase_projeto": "Projeto Executivo",
    "logo_b64": "",
    "logo_nome": "",
}

OPCOES_FASE_PROJETO = [
    "Estudo Preliminar",
    "Anteprojeto",
    "Projeto Legal (Prefeitura)",
    "Projeto Executivo",
    "Compatibilização / Obra",
    "As-Built",
]


def normalizar_cfg_escritorio(cfg_global: dict) -> dict:
    esc = cfg_global.setdefault("escritorio", {})
    for k, v in ESCRITORIO_PADRAO.items():
        esc.setdefault(k, v)
    # Sincroniza carimbo do Caderno A3 caso já exista na sessão
    car = cfg_global.get("carimbo_a3")
    if isinstance(car, dict):
        car["escritorio"] = esc["nome_escritorio"]
        car["autor"] = f"{esc['responsavel']} ({esc['registro_cau']})"
        car["cliente"] = esc["cliente"]
        car["projeto"] = esc["obra"]
        car["endereco"] = esc["endereco_obra"]
        car["revisao"] = esc["revisao_atual"]
    return esc


def obter_logo_bytes(esc: dict) -> bytes | None:
    b64 = str(esc.get("logo_b64") or "").strip()
    if not b64:
        return None
    try:
        return base64.b64decode(b64)
    except Exception:
        return None


def hex_para_rgb_norm(cor_hex: str) -> tuple[float, float, float]:
    h = str(cor_hex or "#1e3a5f").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return (0.118, 0.227, 0.373)
    try:
        return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)
    except Exception:
        return (0.118, 0.227, 0.373)


def renderizar_sidebar_white_label(st_mod, cfg_global: dict) -> dict:
    esc = normalizar_cfg_escritorio(cfg_global)
    with st_mod.expander("🏢 Identidade do Escritório (White-Label)", expanded=False):
        esc["nome_escritorio"] = st_mod.text_input("Nome do Escritório", value=esc["nome_escritorio"], key="wl_nome_esc")
        esc["responsavel"] = st_mod.text_input("Responsável Técnico", value=esc["responsavel"], key="wl_resp")
        esc["registro_cau"] = st_mod.text_input("Registro CAU / CREA", value=esc["registro_cau"], key="wl_cau")
        esc["cliente"] = st_mod.text_input("Nome do Cliente", value=esc["cliente"], key="wl_cliente")
        esc["obra"] = st_mod.text_input("Título da Obra / Projeto", value=esc["obra"], key="wl_obra")
        esc["endereco_obra"] = st_mod.text_input("Endereço da Obra", value=esc["endereco_obra"], key="wl_end")
        c_wl1, c_wl2 = st_mod.columns(2)
        esc["telefone"] = c_wl1.text_input("Telefone", value=esc["telefone"], key="wl_tel")
        esc["email"] = c_wl2.text_input("E-mail", value=esc["email"], key="wl_email")
        esc["site"] = st_mod.text_input("Site / Instagram", value=esc["site"], key="wl_site")

        c_f1, c_f2 = st_mod.columns([1.3, 0.7])
        idx_f = OPCOES_FASE_PROJETO.index(esc["fase_projeto"]) if esc.get("fase_projeto") in OPCOES_FASE_PROJETO else 3
        esc["fase_projeto"] = c_f1.selectbox("Fase Atual", OPCOES_FASE_PROJETO, index=idx_f, key="wl_fase")
        esc["revisao_atual"] = c_f2.text_input("Revisão", value=esc["revisao_atual"], key="wl_rev")

        c_c1, c_c2 = st_mod.columns(2)
        esc["cor_primaria"] = c_c1.color_picker("Cor Primária (PDF/XLSX)", value=esc["cor_primaria"], key="wl_cor1")
        esc["cor_destaque"] = c_c2.color_picker("Cor Destaque", value=esc["cor_destaque"], key="wl_cor2")

        up_logo = st_mod.file_uploader("Logotipo do Escritório (PNG/JPG)", type=["png", "jpg", "jpeg"], key="wl_up_logo")
        if up_logo is not None:
            raw = up_logo.getvalue()
            if len(raw) <= 1_800_000:
                esc["logo_b64"] = base64.b64encode(raw).decode("ascii")
                esc["logo_nome"] = up_logo.name
                st_mod.success(f"Logo '{up_logo.name}' salvo na identidade!")
            else:
                st_mod.warning("Envie um logotipo menor que 1,8 MB.")
        if esc.get("logo_b64"):
            raw_l = obter_logo_bytes(esc)
            if raw_l:
                st_mod.image(raw_l, width=130)
            if st_mod.button("Remover Logo", use_container_width=True, key="wl_rm_logo"):
                esc["logo_b64"] = ""
                esc["logo_nome"] = ""
                st_mod.rerun()

    normalizar_cfg_escritorio(cfg_global)
    return esc


def renderizar_cabecalho_escritorio(st_mod, cfg_global: dict, dados: dict) -> None:
    esc = normalizar_cfg_escritorio(cfg_global)
    cor1 = html.escape(str(esc.get("cor_primaria", "#1e3a5f")))
    cor2 = html.escape(str(esc.get("cor_destaque", "#0284c7")))
    nome_esc = html.escape(str(esc.get("nome_escritorio", "")))
    obra = html.escape(str(esc.get("obra", "")))
    cliente = html.escape(str(esc.get("cliente", "")))
    resp = html.escape(str(esc.get("responsavel", "")))
    cau = html.escape(str(esc.get("registro_cau", "")))
    rev = html.escape(str(esc.get("revisao_atual", "R00")))
    fase = html.escape(str(esc.get("fase_projeto", "Projeto Executivo")))
    n_revs = len(dados.get("revisoes", []))

    logo_html = ""
    if esc.get("logo_b64"):
        mime = "image/jpeg" if str(esc.get("logo_nome", "")).lower().endswith((".jpg", ".jpeg")) else "image/png"
        logo_html = (
            f'<img src="data:{mime};base64,{esc["logo_b64"]}" '
            f'style="height:44px;max-width:140px;object-fit:contain;border-radius:6px;background:#ffffff;padding:3px 6px;" />'
        )

    banner_html = (
        f'<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;'
        f'background:linear-gradient(90deg,{cor1} 0%,#0f172a 100%);'
        f'border-left:5px solid {cor2};border-radius:10px;padding:10px 16px;margin-bottom:10px;'
        f'box-shadow:0 4px 14px rgba(0,0,0,0.22);">'
        f'<div style="display:flex;align-items:center;gap:12px;">'
        f'{logo_html}'
        f'<div>'
        f'<div style="font-size:16px;font-weight:700;color:#ffffff;line-height:1.2;">{nome_esc}</div>'
        f'<div style="font-size:12px;color:#cbd5e1;">'
        f'<b>Obra:</b> {obra} &nbsp;|&nbsp; <b>Cliente:</b> {cliente} &nbsp;|&nbsp; {resp} ({cau})'
        f'</div>'
        f'</div>'
        f'</div>'
        f'<div style="display:flex;align-items:center;gap:8px;">'
        f'<span style="background:rgba(255,255,255,0.12);border:1px solid rgba(255,255,255,0.25);color:#f8fafc;'
        f'padding:4px 10px;border-radius:999px;font-size:11.5px;font-weight:600;">📌 {fase}</span>'
        f'<span style="background:{cor2};color:#ffffff;padding:4px 10px;border-radius:999px;'
        f'font-size:11.5px;font-weight:700;">🏷️ {rev} ({n_revs} hist.)</span>'
        f'</div>'
        f'</div>'
    )
    st_mod.markdown(banner_html, unsafe_allow_html=True)
