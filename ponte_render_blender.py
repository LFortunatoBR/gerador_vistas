r"""
Ponte Local de Renderização Headless para o Blender (Cycles / EEVEE Next / Workbench).
Roda silenciosamente em segundo plano no seu PC (Windows/macOS/Linux) SEM abrir janela do Blender:
- Recebe a cena BIM + parâmetros estilo Enscape via POST /render;
- Executa `blender --background --factory-startup --python ...` em off-screen;
- Retorna SOMENTE a imagem renderizada (PNG / JPEG / WEBP);
- Compatível tanto com o app rodando localmente quanto hospedado no Streamlit Community Cloud
  (suporte completo a CORS + Access-Control-Allow-Private-Network).

Uso:
    python ponte_render_blender.py
    python ponte_render_blender.py --porta 8765 --blender "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
"""

import argparse
import json
import os
import platform
import shutil
import subprocess
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def detectar_blender() -> str:
    no_path = shutil.which("blender")
    if no_path:
        return no_path
    candidatos = []
    if platform.system() == "Windows":
        for ver in ("5.2", "5.1", "5.0", "4.5", "4.4", "4.3", "4.2", "4.1", "4.0", "3.6"):
            candidatos.append(rf"C:\Program Files\Blender Foundation\Blender {ver}\blender.exe")
            candidatos.append(rf"C:\Program Files\Blender Foundation\Blender {ver} LTS\blender.exe")
    elif platform.system() == "Darwin":
        candidatos.append("/Applications/Blender.app/Contents/MacOS/Blender")
    else:
        candidatos.extend(["/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender"])
    for c in candidatos:
        if os.path.isfile(c):
            return c
    return ""


def obter_versao_blender(blender_exe: str) -> str:
    if not blender_exe or not os.path.isfile(blender_exe):
        return "Não encontrado"
    try:
        kw = {"capture_output": True, "text": True, "timeout": 10}
        if platform.system() == "Windows":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        p = subprocess.run([blender_exe, "--version"], **kw)
        primeira = (p.stdout or "").splitlines()[0].strip() if (p.stdout or "").splitlines() else ""
        return primeira or os.path.basename(blender_exe)
    except Exception:
        return os.path.basename(blender_exe)


def criar_handler(blender_exe: str, versao_txt: str, token_seg: str = ""):
    class RenderHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _send_cors(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Render-Token")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Access-Control-Expose-Headers", "X-Render-Time-S, X-Blender-Version")

        def _responder_json(self, code: int, obj: dict):
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self._send_cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_OPTIONS(self):
            self.send_response(204)
            self._send_cors()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            if self.path.split("?")[0] in ("/", "/status", "/health"):
                self._responder_json(200, {
                    "ok": bool(blender_exe and os.path.isfile(blender_exe)),
                    "blender_exe": blender_exe,
                    "versao": versao_txt,
                    "status": "pronto",
                })
                return
            self._responder_json(404, {"ok": False, "erro": "Rota não encontrada"})

        def do_POST(self):
            if self.path.split("?")[0] != "/render":
                self._responder_json(404, {"ok": False, "erro": "Use POST /render"})
                return

            if token_seg:
                t_rec = self.headers.get("X-Render-Token", "").strip()
                if t_rec != token_seg:
                    self._responder_json(403, {"ok": False, "erro": "Token inválido"})
                    return

            if not blender_exe or not os.path.isfile(blender_exe):
                self._responder_json(500, {"ok": False, "erro": f"Blender não encontrado em: {blender_exe}"})
                return

            try:
                tam = int(self.headers.get("Content-Length", "0"))
                bruto = self.rfile.read(tam)
                req_json = json.loads(bruto.decode("utf-8"))
                payload = req_json.get("payload") or {}
                script_bpy = str(req_json.get("script_bpy") or "")
                if not script_bpy.strip():
                    self._responder_json(400, {"ok": False, "erro": "script_bpy ausente no payload"})
                    return
            except Exception as exc:
                self._responder_json(400, {"ok": False, "erro": f"JSON inválido: {exc}"})
                return

            fmt = str((payload.get("enscape") or {}).get("formato", "PNG")).upper()
            ext = ".jpg" if fmt == "JPEG" else (".webp" if fmt == "WEBP" else ".png")
            mime = "image/jpeg" if fmt == "JPEG" else ("image/webp" if fmt == "WEBP" else "image/png")

            t0 = time.time()
            try:
                with tempfile.TemporaryDirectory(prefix="ponte_blender_") as tmpd:
                    cena_p = os.path.join(tmpd, "cena.json")
                    script_p = os.path.join(tmpd, "render_headless.py")
                    out_p = os.path.join(tmpd, f"render{ext}")
                    with open(cena_p, "w", encoding="utf-8") as f:
                        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
                    with open(script_p, "w", encoding="utf-8") as f:
                        f.write(script_bpy)

                    cmd = [blender_exe, "--background", "--factory-startup", "--python", script_p, "--", cena_p, out_p]
                    kw = {"capture_output": True, "text": True, "timeout": 600}
                    if platform.system() == "Windows":
                        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

                    ens = payload.get("enscape") or {}
                    print(f"[Render Off] {ens.get('motor','Cycles')} | {ens.get('largura_px',1280)}x{ens.get('altura_px',720)} | {ens.get('samples',64)} samples...", flush=True)
                    proc = subprocess.run(cmd, **kw)
                    dt = round(time.time() - t0, 1)

                    if os.path.isfile(out_p) and os.path.getsize(out_p) > 200:
                        with open(out_p, "rb") as fi:
                            img_bytes = fi.read()
                        print(f"[OK] Imagem gerada em {dt:.1f}s ({len(img_bytes):,} bytes) -> retornando somente a imagem.", flush=True)
                        self.send_response(200)
                        self._send_cors()
                        self.send_header("Content-Type", mime)
                        self.send_header("Content-Length", str(len(img_bytes)))
                        self.send_header("X-Render-Time-S", str(dt))
                        self.send_header("X-Blender-Version", versao_txt)
                        self.end_headers()
                        self.wfile.write(img_bytes)
                        return

                    err_log = (proc.stderr or proc.stdout or "")[-600:].strip()
                    print(f"[ERRO] Blender saiu com código {proc.returncode}: {err_log}", flush=True)
                    self._responder_json(500, {"ok": False, "erro": f"Blender falhou (código {proc.returncode}): {err_log}"})
            except subprocess.TimeoutExpired:
                self._responder_json(504, {"ok": False, "erro": "Tempo limite de render (600s) excedido."})
            except Exception as exc:
                self._responder_json(500, {"ok": False, "erro": str(exc)})

        def log_message(self, fmt, *args):
            pass

    return RenderHandler


def main():
    ap = argparse.ArgumentParser(description="Ponte Local Headless do Blender para o Gerador BIM")
    ap.add_argument("--host", default="127.0.0.1", help="Endereço de escuta (padrão: 127.0.0.1)")
    ap.add_argument("--porta", type=int, default=8765, help="Porta HTTP (padrão: 8765)")
    ap.add_argument("--blender", default="", help="Caminho completo do blender.exe (opcional)")
    ap.add_argument("--token", default="", help="Token opcional de segurança (para túnel remoto)")
    args = ap.parse_args()

    blender_exe = args.blender.strip() or detectar_blender()
    versao = obter_versao_blender(blender_exe)

    print("=" * 68)
    print("  🎬 PONTE HEADLESS BLENDER — GERADOR VISTAS BIM (ESTILO ENSCAPE)")
    print("=" * 68)
    print(f"  Blender detectado : {blender_exe or 'NÃO ENCONTRADO (use --blender)'}")
    print(f"  Versão            : {versao}")
    print(f"  Endereço local    : http://{args.host}:{args.porta}")
    print("  Modo              : Renderização 100% em OFF (--background), retorna só a imagem")
    print("  Mantenha esta janela minimizada enquanto renderiza no app. (Ctrl+C para sair)")
    print("=" * 68, flush=True)

    srv = ThreadingHTTPServer((args.host, args.porta), criar_handler(blender_exe, versao, args.token.strip()))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nPonte encerrada.")
        srv.server_close()


if __name__ == "__main__":
    main()
