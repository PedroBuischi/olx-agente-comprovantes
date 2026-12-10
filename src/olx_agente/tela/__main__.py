"""Tela de demonstração do agente, no navegador.

Uso (com a base em data/raw/base_candidato):
    python -m olx_agente.tela              # abre http://localhost:8765
    python -m olx_agente.tela --porta 9000 --sem-navegador

Servidor local, só com a biblioteca padrão do Python. Na primeira vez lê e trata
os 150 mil comprovantes (cerca de 30 s) e guarda o resultado em .cache/; nas
próximas sobe em poucos segundos.
"""
from __future__ import annotations

import argparse
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .motor import ROTULO_REGRA, Base


def _handler(base: Base, pagina: bytes):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # silencioso no terminal
            pass

        def _json(self, obj, status=200):
            corpo = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(pagina)))
                self.end_headers()
                self.wfile.write(pagina)
            elif url.path == "/api/inicio":
                self._json({"resumo": base.resumo, "exemplos": base.exemplos, "regras": ROTULO_REGRA,
                            "solicitantes": base.solicitantes()})
            elif url.path == "/api/pedidos":
                self._json(base.lista)
            elif url.path == "/api/pedido":
                pid = parse_qs(url.query).get("id", [""])[0]
                r = base.explicar_id(pid)
                self._json(r if r else {"erro": f"Pedido {pid} não encontrado"}, 200 if r else 404)
            else:
                self.send_error(404)

        def do_POST(self):
            if urlparse(self.path).path != "/api/simular":
                self.send_error(404)
                return
            n = int(self.headers.get("Content-Length") or 0)
            try:
                dados = json.loads(self.rfile.read(n) or b"{}")
            except json.JSONDecodeError:
                self._json({"erro": "JSON inválido"}, 400)
                return
            texto = (dados.get("texto") or "").strip()
            if not texto:
                self._json({"erro": "Escreva o pedido"}, 400)
                return
            self._json(base.simular(texto[:2000], dados.get("solicitante") or ""))

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="Tela de demonstração do agente de comprovantes")
    ap.add_argument("--dados", type=Path, default=Path("data/raw/base_candidato"))
    ap.add_argument("--porta", type=int, default=8765)
    ap.add_argument("--cache", type=Path, default=Path(".cache/tela.pkl"))
    ap.add_argument("--sem-navegador", action="store_true", help="não abre o navegador sozinho")
    args = ap.parse_args()
    if not (args.dados / "pedidos").exists():
        raise SystemExit(f"Base não encontrada em {args.dados}. Descompacte base_candidato.zip em data/raw/ "
                         "(veja docs/rodar_localmente.md).")

    base = Base(args.dados, args.cache)
    pagina = resources.files(__package__).joinpath("pagina.html").read_bytes()
    servidor = ThreadingHTTPServer(("127.0.0.1", args.porta), _handler(base, pagina))
    url = f"http://localhost:{args.porta}"
    print(f"\nTela do agente no ar: {url}  (Ctrl+C para encerrar)")
    if not args.sem_navegador:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrado.")
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
