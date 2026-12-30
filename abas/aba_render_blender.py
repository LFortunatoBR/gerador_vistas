"""
Aba: 🎬 Render Blender (Enscape) — Renderização Headless ("em off") com os motores padrão
do Blender (Cycles, EEVEE Next e Workbench) retornando SOMENTE a imagem renderizada!
"""

import base64
import io
import json
import os
import zipfile
import streamlit as st
import streamlit.components.v1 as components

from motores import motor_render_blender as mrb


def _ler_arquivo_raiz(nome: str, fallback: str = "") -> str:
    for cand in (nome, os.path.join(os.path.dirname(os.path.dirname(__file__)), nome)):
        if os.path.isfile(cand):
            try:
                with open(cand, "r", encoding="utf-8") as f:
                    return f.read()
            except Exception:
                pass
    return fallback


def _gerar_zip_ponte_windows() -> bytes:
    ponte_py = _ler_arquivo_raiz("ponte_render_blender.py", "")
    bat_txt = _ler_arquivo_raiz(
        "iniciar_ponte_blender.bat",
        '@echo off\ntitle Ponte Render Blender Headless\npython "%~dp0ponte_render_blender.py" --host 127.0.0.1 --porta 8765\npause\n',
    )
    readme = (
        "PONTE HEADLESS DO BLENDER (GERADOR VISTAS BIM — ESTILO ENSCAPE)\n"
        "===============================================================\n\n"
        "1. Extraia os arquivos em qualquer pasta no seu Windows (ex.: C:\\PonteBlender).\n"
        "2. Dê duplo clique em 'iniciar_ponte_blender.bat' (ou rode: python ponte_render_blender.py).\n"
        "3. Ele detecta automaticamente o Blender 5.2 (ou 4.x/3.6) e escuta em http://127.0.0.1:8765.\n"
        "4. Volte ao app no navegador e clique em '🎬 Renderizar em OFF no Blender'.\n"
        "5. O Blender renderiza sem abrir janela e retorna somente a imagem pronta na tela!\n\n"
        "OPCIONAL (acesso remoto pelo celular / outro PC):\n"
        "   cloudflared tunnel --url http://127.0.0.1:8765\n"
        "   Cole a URL https://xxxx.trycloudflare.com no modo 'Ponte Remota / Túnel HTTPS'.\n"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if ponte_py:
            zf.writestr("ponte_render_blender.py", ponte_py)
        zf.writestr("iniciar_ponte_blender.bat", bat_txt)
        zf.writestr("LEIA_ME_PONTE_BLENDER.txt", readme)
    return buf.getvalue()


def _gerar_zip_render_offline(payload: dict) -> bytes:
    fmt = str((payload.get("enscape") or {}).get("formato", "PNG")).upper()
    ext = ".jpg" if fmt == "JPEG" else (".webp" if fmt == "WEBP" else ".png")
    bat_off = (
        "@echo off\n"
        "set BLENDER=blender\n"
        'if exist "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe" set BLENDER="C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe"\n'
        'if exist "C:\\Program Files\\Blender Foundation\\Blender 4.2\\blender.exe" if "%BLENDER%"=="blender" set BLENDER="C:\\Program Files\\Blender Foundation\\Blender 4.2\\blender.exe"\n'
        "echo Renderizando cena em OFF no Blender...\n"
        f'%BLENDER% --background --factory-startup --python "%~dp0render_headless.py" -- "%~dp0cena.json" "%~dp0render_final{ext}"\n'
        f'if exist "%~dp0render_final{ext}" start "" "%~dp0render_final{ext}"\n'
        "pause\n"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("cena.json", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
        zf.writestr("render_headless.py", mrb.obter_script_bpy_render())
        zf.writestr("RENDERIZAR_EM_OFF.bat", bat_off)
    return buf.getvalue()


_HTML_BRIDGE_RENDER = '<!DOCTYPE html>\n<html lang="pt-BR">\n<head>\n<meta charset="utf-8" />\n<style>\n  * { box-sizing: border-box; font-family: system-ui, -apple-system, Segoe UI, sans-serif; }\n  body { margin: 0; padding: 0; background: #0f172a; color: #f8fafc; }\n  .wrap { border: 1px solid #334155; border-radius: 10px; background: #0b1220; padding: 12px; }\n  .bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; justify-content: space-between; margin-bottom: 10px; }\n  .badge { display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; background: #1e293b; border: 1px solid #334155; }\n  .badge.ok { color: #4ade80; border-color: #16a34a; background: rgba(22,163,74,0.14); }\n  .badge.err { color: #fca5a5; border-color: #dc2626; background: rgba(220,38,38,0.14); }\n  .badge.run { color: #38bdf8; border-color: #0284c7; background: rgba(2,132,199,0.18); }\n  .btn { cursor: pointer; border: 1px solid #334155; border-radius: 8px; padding: 8px 14px; font-size: 13px; font-weight: 700; background: #1e293b; color: #f8fafc; transition: all .15s; }\n  .btn:hover { background: #334155; }\n  .btn.primary { background: #ea580c; border-color: #f97316; color: #fff; }\n  .btn.primary:hover { background: #c2410c; }\n  .btn.primary:disabled { opacity: 0.55; cursor: wait; }\n  .btn.dl { background: #0284c7; border-color: #38bdf8; color: #fff; text-decoration: none; display: none; }\n  .stage { position: relative; min-height: 360px; max-height: 540px; border: 1px dashed #334155; border-radius: 8px; display: flex; align-items: center; justify-content: center; overflow: hidden; background: radial-gradient(circle at center, #111c33 0%, #070c17 100%); }\n  .stage img { max-width: 100%; max-height: 536px; object-fit: contain; display: none; border-radius: 4px; }\n  .placeholder { text-align: center; padding: 24px; color: #94a3b8; font-size: 13px; line-height: 1.5; max-width: 560px; }\n  .meta { margin-top: 8px; font-size: 11.5px; color: #94a3b8; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; }\n</style>\n</head>\n<body>\n<div class="wrap">\n  <div class="bar">\n    <span id="rb-badge" class="badge">⏳ Verificando Ponte Local do Blender...</span>\n    <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">\n      <button id="rb-ping" class="btn" type="button">🔄 Testar Link</button>\n      <button id="rb-go" class="btn primary" type="button">🎬 Renderizar em OFF no Blender</button>\n      <a id="rb-dl" class="btn dl" download="render_blender.png">⬇️ Baixar Imagem Renderizada</a>\n    </div>\n  </div>\n  <div class="stage">\n    <div id="rb-ph" class="placeholder">\n      Clique em <b>🎬 Renderizar em OFF no Blender</b>.<br/>\n      O Blender será executado em segundo plano (<code>--background</code>) usando as opções Enscape selecionadas acima e devolverá <b>somente a imagem final renderizada</b> aqui.\n    </div>\n    <img id="rb-img" alt="Imagem Renderizada pelo Blender" />\n  </div>\n  <div class="meta">\n    <span id="rb-info">Motor: __RESUMO_MOTOR__</span>\n    <span id="rb-timer"></span>\n  </div>\n</div>\n\n<script id="rb-cfg" type="application/json">__BRIDGE_JSON__</script>\n<script>\n(function() {\n  const cfg = JSON.parse(document.getElementById(\'rb-cfg\').textContent || \'{}\');\n  const baseUrl = String(cfg.url_ponte || \'http://127.0.0.1:8765\').replace(/\\/+$/, \'\');\n  const token = String(cfg.token || \'\');\n  const badge = document.getElementById(\'rb-badge\');\n  const btnPing = document.getElementById(\'rb-ping\');\n  const btnGo = document.getElementById(\'rb-go\');\n  const btnDl = document.getElementById(\'rb-dl\');\n  const imgEl = document.getElementById(\'rb-img\');\n  const phEl = document.getElementById(\'rb-ph\');\n  const timerEl = document.getElementById(\'rb-timer\');\n\n  let lastBlobUrl = null;\n  let tickTimer = null;\n\n  function setBadge(txt, cls) {\n    badge.textContent = txt;\n    badge.className = \'badge\' + (cls ? (\' \' + cls) : \'\');\n  }\n\n  async function testarConexao() {\n    setBadge(\'⏳ Conectando a \' + baseUrl + \'...\', \'\');\n    try {\n      const ctrl = new AbortController();\n      const t = setTimeout(function() { ctrl.abort(); }, 3500);\n      const r = await fetch(baseUrl + \'/status\', { method: \'GET\', mode: \'cors\', signal: ctrl.signal });\n      clearTimeout(t);\n      const j = await r.json();\n      if (j && j.ok) {\n        setBadge(\'🟢 Link Ativo: \' + (j.versao || \'Blender\') + \' (Headless OFF)\', \'ok\');\n        return true;\n      }\n      setBadge(\'🟡 Ponte ativa, mas Blender não encontrado no PC\', \'err\');\n      return false;\n    } catch (e) {\n      setBadge(\'🔴 Ponte Offline em \' + baseUrl + \' — execute iniciar_ponte_blender.bat no Windows\', \'err\');\n      return false;\n    }\n  }\n\n  async function renderizarAgora() {\n    btnGo.disabled = true;\n    btnDl.style.display = \'none\';\n    const t0 = Date.now();\n    setBadge(\'⚙️ Blender renderizando em OFF (--background)...\', \'run\');\n    phEl.style.display = \'block\';\n    phEl.innerHTML = \'⏳ <b>Renderizando em segundo plano no Blender...</b><br/>Nenhuma janela do Blender será aberta. Aguarde a imagem final retornar.\';\n    imgEl.style.display = \'none\';\n\n    if (tickTimer) clearInterval(tickTimer);\n    tickTimer = setInterval(function() {\n      const seg = ((Date.now() - t0) / 1000).toFixed(1);\n      timerEl.textContent = \'⏱️ Tempo decorrido: \' + seg + \'s\';\n    }, 200);\n\n    try {\n      const headers = { \'Content-Type\': \'application/json\' };\n      if (token) headers[\'X-Render-Token\'] = token;\n      const resp = await fetch(baseUrl + \'/render\', {\n        method: \'POST\',\n        mode: \'cors\',\n        headers: headers,\n        body: JSON.stringify({ payload: cfg.payload, script_bpy: cfg.script_bpy })\n      });\n      clearInterval(tickTimer);\n      if (!resp.ok) {\n        const txtErr = await resp.text();\n        setBadge(\'🔴 Erro na renderização (\' + resp.status + \')\', \'err\');\n        phEl.innerHTML = \'⚠️ <b>Falha no Blender:</b><br/><code style="color:#fca5a5;">\' + txtErr.slice(0, 420) + \'</code>\';\n        btnGo.disabled = false;\n        return;\n      }\n      const blob = await resp.blob();\n      const dt = resp.headers.get(\'X-Render-Time-S\') || ((Date.now() - t0) / 1000).toFixed(1);\n      const bVer = resp.headers.get(\'X-Blender-Version\') || \'Blender\';\n      if (lastBlobUrl) URL.revokeObjectURL(lastBlobUrl);\n      lastBlobUrl = URL.createObjectURL(blob);\n      imgEl.src = lastBlobUrl;\n      imgEl.style.display = \'block\';\n      phEl.style.display = \'none\';\n\n      const fmt = String((cfg.payload && cfg.payload.enscape && cfg.payload.enscape.formato) || \'PNG\').toLowerCase();\n      const ext = fmt === \'jpeg\' ? \'jpg\' : fmt;\n      btnDl.href = lastBlobUrl;\n      btnDl.download = \'render_blender_\' + Date.now() + \'.\' + ext;\n      btnDl.style.display = \'inline-block\';\n\n      setBadge(\'🟢 Renderizado em \' + dt + \'s (\' + bVer + \')\', \'ok\');\n      timerEl.textContent = \'✅ \' + Math.round(blob.size / 1024) + \' KB • \' + dt + \'s\';\n    } catch (e) {\n      clearInterval(tickTimer);\n      setBadge(\'🔴 Sem resposta da Ponte Local (\' + baseUrl + \')\', \'err\');\n      phEl.innerHTML = \'⚠️ Não foi possível enviar a cena para <code>\' + baseUrl + \'</code>.<br/>\'\n        + \'1) Baixe e execute <b>iniciar_ponte_blender.bat</b> no seu Windows.<br/>\'\n        + \'2) Se o navegador bloquear localhost por HTTPS, use o modo <b>Ponte Remota / Túnel HTTPS</b> (cloudflared) ou rode o app localmente.\';\n    }\n    btnGo.disabled = false;\n  }\n\n  btnPing.addEventListener(\'click\', testarConexao);\n  btnGo.addEventListener(\'click\', renderizarAgora);\n  testarConexao();\n})();\n</script>\n</body>\n</html>\n'


def renderizar_aba_render_blender(
    dados: dict,
    cfg: dict,
    modelo_3d_ativo: dict,
    m3d_mod=None,
    ui_3d_mod=None,
) -> None:
    rb = mrb.garantir_cfg_render_blender(cfg)
    st.session_state.setdefault("blender_renders_galeria", [])

    st.subheader("🎬 Renderização Blender em OFF — Painel Estilo Enscape (Cycles / EEVEE Next / Workbench)")
    st.caption(
        "Conecta diretamente ao seu **Blender** rodando em segundo plano (`--background` — sem abrir interface gráfica) "
        "e devolve **somente a imagem renderizada** usando os motores padrão do Blender com controles equivalentes ao **Enscape**."
    )

    # 1. PRESETS RÁPIDOS ESTILO ENSCAPE
    st.markdown("**⚡ Presets Visuais Rápidos (Estilo Enscape):**")
    p_cols = st.columns(len(mrb.PRESETS_RAPIDOS_ENSCAPE))
    for col_p, (nome_p, vals_p) in zip(p_cols, mrb.PRESETS_RAPIDOS_ENSCAPE.items()):
        if col_p.button(nome_p, use_container_width=True, key=f"rb_preset_{nome_p}"):
            rb.update(vals_p)
            st.toast(f"Preset '{nome_p}' aplicado!", icon="🎨")
            st.rerun()

    # 2. CONFIGURAÇÃO DO LINK COM O BLENDER
    blender_auto = mrb.detectar_blender_local()
    op_conex = [
        "Ponte Navegador ➔ Blender Local (funciona no Streamlit Cloud)",
        "Blender Local Direto (Streamlit rodando no mesmo PC)",
        "Ponte Remota / Túnel HTTPS (Cloudflare Tunnel / Rede Local)",
    ]
    if blender_auto and rb.get("modo_conexao") not in op_conex:
        rb["modo_conexao"] = op_conex[1]

    with st.expander("🔌 Link com o Blender (Execução 100% em OFF / Headless)", expanded=not bool(blender_auto)):
        cx1, cx2, cx3 = st.columns([1.45, 1.25, 0.95])
        idx_cx = op_conex.index(rb["modo_conexao"]) if rb.get("modo_conexao") in op_conex else 0
        rb["modo_conexao"] = cx1.selectbox("Modo de Link com o Blender:", op_conex, index=idx_cx, key="rb_modo_cx")

        if rb["modo_conexao"] == op_conex[1]:
            rb["blender_exe"] = cx2.text_input("Caminho do blender.exe:", value=str(rb.get("blender_exe") or blender_auto), key="rb_exe_txt")
            if os.path.isfile(rb["blender_exe"]):
                cx3.success("🟢 Blender encontrado")
            else:
                cx3.warning("🔴 Executável não encontrado neste servidor (use o modo Ponte!)")
        else:
            lbl_u = "URL da Ponte Local:" if rb["modo_conexao"] == op_conex[0] else "URL do Túnel HTTPS / IP:"
            rb["url_ponte"] = cx2.text_input(lbl_u, value=str(rb.get("url_ponte") or "http://127.0.0.1:8765"), key="rb_url_ponte")
            rb["token_ponte"] = cx3.text_input("Token (opcional):", value=str(rb.get("token_ponte") or ""), type="password", key="rb_tok_ponte")

        d_p1, d_p2 = st.columns([1.5, 1.0])
        d_p1.caption(
            "Para renderizar em off no seu Windows mesmo usando o app no Streamlit Cloud, baixe a **Ponte Local (`.ZIP`)**, "
            "extraia em qualquer pasta e dê duplo clique em **`iniciar_ponte_blender.bat`**."
        )
        d_p2.download_button(
            "📥 Baixar Ponte Local do Blender (.ZIP)",
            data=_gerar_zip_ponte_windows(),
            file_name="Ponte_Blender_Headless_Windows.zip",
            mime="application/zip",
            use_container_width=True,
            key="dl_zip_ponte_win",
        )

    # 3. PAINEL DE CONFIGURAÇÕES VISUAIS ESTILO ENSCAPE (4 ABAS)
    t_cam, t_est, t_img, t_atm = st.tabs([
        "📷 1. Câmera & Enquadramento",
        "🎨 2. Estilo & Motor Blender (Main)",
        "🖼️ 3. Imagem & Pós-Produção (Image)",
        "☀️ 4. Atmosfera, Céu & Saída (Sky / Output)",
    ])

    hdri_b64, hdri_ext = "", ".hdr"

    with t_cam:
        col_c1, col_c2 = st.columns([1.15, 1.05])
        with col_c1:
            op_cam_p = [
                "Interior — Ambiente Selecionado",
                "Exterior — Fachada Frontal (Sul)",
                "Exterior — Fachada Posterior (Norte)",
                "Exterior — Lateral Leste",
                "Exterior — Lateral Oeste",
                "Aérea / Isométrica (Maquete)",
                "Manual (Coordenadas X, Y, Z)",
            ]
            rb["preset_camera"] = st.selectbox(
                "Ponto de Vista da Câmera:",
                op_cam_p,
                index=op_cam_p.index(rb["preset_camera"]) if rb.get("preset_camera") in op_cam_p else 0,
                key="rb_cam_preset",
            )
            nomes_ambs = [a["nome"] for a in (dados.get("ambientes") or [])]
            if rb["preset_camera"] == op_cam_p[0] and nomes_ambs:
                idx_a = nomes_ambs.index(rb["ambiente_cam"]) if rb.get("ambiente_cam") in nomes_ambs else 0
                rb["ambiente_cam"] = st.selectbox("Ambiente:", nomes_ambs, index=idx_a, key="rb_cam_amb")

            p1, p2 = st.columns([1.25, 0.95])
            rb["projecao"] = p1.selectbox(
                "Projeção (Enscape Projection):",
                mrb.OPCOES_PROJECAO_CAM,
                index=mrb.OPCOES_PROJECAO_CAM.index(rb["projecao"]) if rb.get("projecao") in mrb.OPCOES_PROJECAO_CAM else 0,
                key="rb_cam_proj",
            )
            rb["lente_mm"] = p2.slider("Lente / Campo de Visão (mm):", 14.0, 85.0, float(rb.get("lente_mm", 24.0)), 1.0, help="18–24 mm = grande angular para interiores; 35–50 mm = fachadas", key="rb_cam_lens")

            cam_pos, cam_alvo = mrb.calcular_camera_por_preset(dados, cfg, rb)
            if rb["preset_camera"] == "Manual (Coordenadas X, Y, Z)":
                m1, m2, m3 = st.columns(3)
                rb["cam_x"] = m1.number_input("Câmera X (m)", value=float(rb["cam_x"]), step=0.25, key="rb_cx")
                rb["cam_y"] = m2.number_input("Câmera Y (m)", value=float(rb["cam_y"]), step=0.25, key="rb_cy")
                rb["cam_z"] = m3.number_input("Câmera Z (m)", value=float(rb["cam_z"]), step=0.10, key="rb_cz")
                a1, a2, a3 = st.columns(3)
                rb["alvo_x"] = a1.number_input("Alvo X (m)", value=float(rb["alvo_x"]), step=0.25, key="rb_ax")
                rb["alvo_y"] = a2.number_input("Alvo Y (m)", value=float(rb["alvo_y"]), step=0.25, key="rb_ay")
                rb["alvo_z"] = a3.number_input("Alvo Z (m)", value=float(rb["alvo_z"]), step=0.10, key="rb_az")
                cam_pos, cam_alvo = mrb.calcular_camera_por_preset(dados, cfg, rb)
            else:
                rb["cam_x"], rb["cam_y"], rb["cam_z"] = cam_pos
                rb["alvo_x"], rb["alvo_y"], rb["alvo_z"] = cam_alvo

            df1, df2, df3 = st.columns([0.9, 1.0, 1.0])
            rb["usar_dof"] = df1.checkbox("Depth of Field (Bokeh)", value=bool(rb.get("usar_dof", False)), key="rb_dof_on")
            rb["dof_fstop"] = df2.slider("Abertura (f-stop)", 1.4, 16.0, float(rb.get("dof_fstop", 4.0)), 0.2, disabled=not rb["usar_dof"], key="rb_dof_f")
            rb["dof_foco_m"] = df3.number_input("Foco (m)", 0.5, 80.0, float(rb.get("dof_foco_m", 4.5)), 0.5, disabled=not rb["usar_dof"], key="rb_dof_d")

            op_t1, op_t2 = st.columns(2)
            rb["ocultar_teto_topo"] = op_t1.checkbox("Ocultar Telhado/Laje Sup. (Corte Maquete)", value=bool(rb.get("ocultar_teto_topo", False)), key="rb_oc_teto")
            rb["incluir_mep_visivel"] = op_t2.checkbox("Exibir Caixas Elétricas / Pontos Hidro", value=bool(rb.get("incluir_mep_visivel", False)), key="rb_inc_mep")

        with col_c2:
            st.plotly_chart(mrb.criar_mapa_camera_2d_plotly(dados, cam_pos, cam_alvo, float(rb["lente_mm"])), use_container_width=True)

    with t_est:
        e1, e2, e3 = st.columns(3)
        rb["motor"] = e1.selectbox("Motor Padrão do Blender:", mrb.OPCOES_MOTOR_BLENDER, index=mrb.OPCOES_MOTOR_BLENDER.index(rb["motor"]) if rb.get("motor") in mrb.OPCOES_MOTOR_BLENDER else 0, key="rb_motor")
        rb["dispositivo"] = e2.selectbox("Processamento (Cycles):", mrb.OPCOES_DISPOSITIVO, index=mrb.OPCOES_DISPOSITIVO.index(rb["dispositivo"]) if rb.get("dispositivo") in mrb.OPCOES_DISPOSITIVO else 0, key="rb_disp")
        rb["estilo"] = e3.selectbox("Modo de Estilo (Enscape Style):", mrb.OPCOES_ESTILO_ENSCAPE, index=mrb.OPCOES_ESTILO_ENSCAPE.index(rb["estilo"]) if rb.get("estilo") in mrb.OPCOES_ESTILO_ENSCAPE else 0, key="rb_estilo")

        e4, e5, e6, e7 = st.columns([1.2, 1.0, 0.85, 0.85])
        q_keys = list(mrb.OPCOES_QUALIDADE.keys())
        rb["qualidade"] = e4.selectbox("Qualidade de Renderização:", q_keys, index=q_keys.index(rb["qualidade"]) if rb.get("qualidade") in q_keys else 1, key="rb_qual")
        rb["contornos_pct"] = e5.slider("Contornos / Outlines (%):", 0, 100, int(rb.get("contornos_pct", 0)), 5, help="Adiciona traço arquitetônico estilo Enscape (Freestyle)", key="rb_outlines")
        rb["max_bounces"] = e6.number_input("Max Bounces", 2, 16, int(rb.get("max_bounces", 8)), 1, key="rb_bounces")
        rb["denoise_ai"] = e7.checkbox("Denoise AI (OIDN)", value=bool(rb.get("denoise_ai", True)), key="rb_denoise")

    with t_img:
        i1, i2, i3 = st.columns(3)
        op_cm = ["AgX", "Filmic", "Standard"]
        rb["color_mgmt"] = i1.selectbox("Color Management:", op_cm, index=op_cm.index(rb["color_mgmt"]) if rb.get("color_mgmt") in op_cm else 0, key="rb_cm")
        rb["look_cor"] = i2.selectbox("Contraste / Look:", mrb.OPCOES_LOOK_COR, index=mrb.OPCOES_LOOK_COR.index(rb["look_cor"]) if rb.get("look_cor") in mrb.OPCOES_LOOK_COR else 5, key="rb_look")
        rb["exposicao_ev"] = i3.slider("Exposição (EV):", -4.0, 4.0, float(rb.get("exposicao_ev", 0.0)), 0.1, key="rb_ev")

        i4, i5, i6, i7 = st.columns(4)
        rb["temp_cor_k"] = i4.slider("Temperatura Cor (K):", 2500, 10000, int(rb.get("temp_cor_k", 5800)), 100, key="rb_kelv")
        rb["saturacao"] = i5.slider("Saturação (%):", 0, 200, int(rb.get("saturacao", 105)), 5, key="rb_sat")
        rb["bloom_pct"] = i6.slider("Bloom / Glow (%):", 0, 100, int(rb.get("bloom_pct", 15)), 5, key="rb_bloom")
        rb["vinheta_pct"] = i7.slider("Vinheta (%):", 0, 100, int(rb.get("vinheta_pct", 10)), 5, key="rb_vin")

    with t_atm:
        a1, a2, a3, a4 = st.columns([1.25, 0.9, 0.9, 0.95])
        rb["tipo_ceu"] = a1.selectbox("Fonte de Céu (Sky):", mrb.OPCOES_CEU_TIPO, index=mrb.OPCOES_CEU_TIPO.index(rb["tipo_ceu"]) if rb.get("tipo_ceu") in mrb.OPCOES_CEU_TIPO else 0, key="rb_ceu")
        rb["hora_dia"] = a2.slider("Hora do Dia (h):", 5.0, 22.0, float(rb.get("hora_dia", 10.5)), 0.25, key="rb_hora")
        rb["azimute_sol"] = a3.slider("Azimute Solar (°):", 0.0, 360.0, float(rb.get("azimute_sol", 135.0)), 5.0, key="rb_azim")
        rb["intensidade_sol"] = a4.slider("Intensidade Sol:", 0.1, 3.0, float(rb.get("intensidade_sol", 1.0)), 0.1, key="rb_sol_int")

        if "HDRI" in rb["tipo_ceu"]:
            h1, h2, h3, h4 = st.columns([1.3, 1.1, 0.8, 0.8])
            rb["hdri_caminho_local"] = h1.text_input("Caminho HDRI no PC (ex.: C:\\HDRIs\\ceu_8k.hdr):", value=str(rb.get("hdri_caminho_local") or ""), key="rb_hdri_path")
            up_hdri = h2.file_uploader("Ou enviar .hdr / .exr:", type=["hdr", "exr"], key="rb_hdri_up")
            if up_hdri is not None:
                hdri_b64 = base64.b64encode(up_hdri.getvalue()).decode("ascii")
                hdri_ext = os.path.splitext(up_hdri.name)[1] or ".hdr"
            rb["hdri_forca"] = h3.slider("Força HDRI:", 0.1, 4.0, float(rb.get("hdri_forca", 1.0)), 0.1, key="rb_hdri_str")
            rb["hdri_rotacao_graus"] = h4.slider("Rotação (°):", 0.0, 360.0, float(rb.get("hdri_rotacao_graus", 0.0)), 10.0, key="rb_hdri_rot")

        o1, o2, o3, o4, o5 = st.columns([1.25, 0.9, 0.9, 0.75, 0.85])
        res_keys = list(mrb.OPCOES_RESOLUCAO.keys())
        rb["resolucao_preset"] = o1.selectbox("Resolução (Output):", res_keys, index=res_keys.index(rb["resolucao_preset"]) if rb.get("resolucao_preset") in res_keys else 0, key="rb_res_p")
        rb["nevoa_pct"] = o2.slider("Névoa / Fog (%):", 0, 100, int(rb.get("nevoa_pct", 5)), 5, key="rb_fog")
        rb["luzes_artificiais_pct"] = o3.slider("Luzes Internas (%):", 0, 250, int(rb.get("luzes_artificiais_pct", 100)), 10, key="rb_luz_int")
        rb["formato"] = o4.selectbox("Formato:", mrb.OPCOES_FORMATO_SAIDA, index=mrb.OPCOES_FORMATO_SAIDA.index(rb["formato"]) if rb.get("formato") in mrb.OPCOES_FORMATO_SAIDA else 0, key="rb_fmt")
        rb["fundo_transparente"] = o5.checkbox("Fundo Alpha (Transp.)", value=bool(rb.get("fundo_transparente", False)), key="rb_alpha")
        if rb["resolucao_preset"] == "Personalizada":
            cw1, cw2 = st.columns(2)
            rb["largura_px"] = cw1.number_input("Largura (px)", 320, 4096, int(rb.get("largura_px", 1600)), 64, key="rb_wpx")
            rb["altura_px"] = cw2.number_input("Altura (px)", 240, 4096, int(rb.get("altura_px", 900)), 64, key="rb_hpx")

    # 4. MONTAGEM DA CENA & EXECUÇÃO HEADLESS (RETORNA SOMENTE A IMAGEM!)
    pavs = dados.get("pavimentos", [])
    modelo_render = (
        ui_3d_mod.construir_modelo_3d_empilhado(dados, cfg, m3d_mod, modelo_3d_ativo)
        if (len(pavs) > 1 and ui_3d_mod is not None and m3d_mod is not None)
        else modelo_3d_ativo
    )
    payload = mrb.montar_payload_render_blender(dados, cfg, modelo_render, hdri_bytes_b64=hdri_b64, hdri_ext=hdri_ext)
    ens_p = payload["enscape"]
    resumo_motor = f"{ens_p['motor'].split('(')[0].strip()} • {ens_p['estilo'].split('(')[0].strip()} • {ens_p['largura_px']}×{ens_p['altura_px']} • {ens_p['samples']} samples • {len(payload['camadas'])} camadas • {len(payload['luzes'])} luzes"

    st.divider()

    if rb["modo_conexao"] == op_conex[0]:
        bridge_cfg = {
            "url_ponte": rb["url_ponte"],
            "token": rb.get("token_ponte", ""),
            "payload": payload,
            "script_bpy": mrb.obter_script_bpy_render(),
        }
        bridge_json = json.dumps(bridge_cfg, ensure_ascii=False, separators=(",", ":")).replace("</", r"<\/")
        html_widget = _HTML_BRIDGE_RENDER.replace("__BRIDGE_JSON__", bridge_json).replace("__RESUMO_MOTOR__", resumo_motor)
        components.html(html_widget, height=580, scrolling=False)

    else:
        st.caption(f"⚙️ **Configuração atual:** {resumo_motor}")
        b_go, b_off = st.columns([1.4, 1.0])
        if b_go.button("🎬 Renderizar Agora em OFF no Blender", type="primary", use_container_width=True, key="btn_rb_render_py"):
            with st.spinner("Renderizando em segundo plano no Blender (--background)... Aguarde o retorno da imagem final."):
                if rb["modo_conexao"] == op_conex[1]:
                    ok, img_b, mime, msg, dt = mrb.renderizar_blender_local(payload, rb["blender_exe"])
                else:
                    ok, img_b, mime, msg, dt = mrb.renderizar_via_ponte_http(payload, rb["url_ponte"], rb.get("token_ponte", ""))
            if ok and img_b:
                st.session_state["blender_renders_galeria"].insert(0, {
                    "bytes": img_b, "mime": mime, "resumo": f"{resumo_motor} ({dt:.1f}s)",
                    "ext": "jpg" if ens_p["formato"] == "JPEG" else ens_p["formato"].lower(),
                })
                st.session_state["blender_renders_galeria"] = st.session_state["blender_renders_galeria"][:6]
                st.success(f"✅ {msg}")
            else:
                st.error(f"🔴 {msg}")

        b_off.download_button(
            "📦 Baixar Cena + Script Headless (.ZIP Offline)",
            data=_gerar_zip_render_offline(payload),
            file_name="cena_blender_headless_enscape.zip",
            mime="application/zip",
            use_container_width=True,
            key="dl_rb_zip_off_1",
        )

        gal = st.session_state.get("blender_renders_galeria") or []
        if gal:
            ult = gal[0]
            st.image(ult["bytes"], caption=f"🎬 {ult['resumo']}", use_container_width=True)
            st.download_button(
                f"⬇️ Baixar Imagem Renderizada (.{ult['ext'].upper()})",
                data=ult["bytes"],
                file_name=f"render_blender_enscape.{ult['ext']}",
                mime=ult["mime"],
                type="primary",
                use_container_width=True,
                key="dl_rb_img_last",
            )
            if len(gal) > 1:
                with st.expander(f"🖼️ Histórico de Renders desta Sessão ({len(gal)})", expanded=False):
                    cols_g = st.columns(min(3, len(gal)))
                    for idx_g, it_g in enumerate(gal):
                        cols_g[idx_g % 3].image(it_g["bytes"], caption=it_g["resumo"], use_container_width=True)

    if rb["modo_conexao"] == op_conex[0]:
        st.download_button(
            "📦 Alternativa Offline: Baixar Cena + Script Headless (.ZIP — 1 clique no Windows)",
            data=_gerar_zip_render_offline(payload),
            file_name="cena_blender_headless_enscape.zip",
            mime="application/zip",
            use_container_width=True,
            key="dl_rb_zip_off_2",
        )
