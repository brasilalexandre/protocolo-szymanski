import io, json, sys, threading, zipfile, tempfile, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import diario_monitor as dm

TEXTO = ("Intimação: JOAO DA SILVA  reclamante, vs EMPRESA X. Advogado: Fulano\nde  Tal (OAB/PR 12.345). "
         "Discute-se horas in itinere e o Tema 1.118 do STF. Outro: José Pereira.")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/api/v1/caderno/TRT9/2026-12-03/D":
            body = json.dumps({"status": "ok", "data": {"url": f"http://127.0.0.1:{self.server.server_port}/f.zip"}}).encode()
        elif self.path == "/f.zip":
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as z: z.writestr("caderno.txt", TEXTO)
            body = b.getvalue()
        else:
            self.send_error(404); return
        self.send_response(200); self.end_headers(); self.wfile.write(body)

class T(unittest.TestCase):
    def test_fim_a_fim(self):
        srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d, "c.json"); cfg.write_text(json.dumps({
                "tribunal": "TRT9", "saida": d, "clientes": ["João da Silva", "Jose Pereira", "Ninguem Aqui"],
                "advogados": [{"nome": "Fulano de Tal", "oab": [{"uf": "PR", "numero": "12345"}]}],
                "teses": {"itinere": "horas\\s+in\\s+itinere", "t1118": r"TEMA\s+1\.?118"}}))
            dm.main(["--config", str(cfg), "--data", "2026-12-03"], base=f"http://127.0.0.1:{srv.server_port}")
            rel = Path(d, "2026-12-03.md").read_text()
        for esperado in ("João da Silva", "Jose Pereira", "Fulano de Tal", "OAB/PR 12345", "itinere", "t1118"):
            self.assertIn(esperado, rel)
        self.assertNotIn("Ninguem Aqui", rel)
        srv.shutdown()

if __name__ == "__main__": unittest.main()
