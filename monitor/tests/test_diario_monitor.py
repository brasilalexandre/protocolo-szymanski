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

class Busca(unittest.TestCase):
    regras = dm.compilar({"clientes": ["João da Silva"],
                          "advogados": [{"nome": "Zé Ninguém", "oab": [{"uf": "PR", "numero": "12345"}]}]})

    def achar(self, dados):
        return {a["regra"] for a in dm.buscar(dados, self.regras)}

    def test_json_decodificado(self):
        for texto in ("Autor JOÃO DA SILVA x", "Autor:\nJOÃO DA SILVA", "<b>JO&Atilde;O</b> <i>DA SILVA</i>"):
            for ascii_ in (True, False):
                dados = json.dumps({"status": "ok", "items": [{"texto": texto}]}, ensure_ascii=ascii_).encode()
                self.assertEqual(self.achar(dados), {"João da Silva"}, (texto, ascii_))

    def test_oab_em_campos_separados(self):
        adv = {"advogado": {"nome": "X", "numero_oab": "12345", "uf_oab": "PR"}}
        self.assertEqual(self.achar(json.dumps([{"destinatarioadvogados": [adv]}]).encode()), {"OAB/PR 12345"})

    def test_formatos_de_oab(self):
        for t in ("OAB/PR 12.345", "OAB PR012345", "OAB 12.345/PR", "OAB/PR nº 12345", "OAB: 12345-PR", "OAB/PR 12345-A"):
            self.assertTrue(self.achar(t.encode()), t)
        for t in ("OAB/PR 112345", "OAB/PR 123456", "OAB 12345/SC", "OAB/SC 12345"):
            self.assertFalse(self.achar(t.encode()), t)

    def test_latin1(self):
        self.assertEqual(self.achar("Autor JOÃO DA SILVA".encode("cp1252")), {"João da Silva"})

    def test_pdf_ilegivel_avisa(self):
        avisos = []
        dm.buscar(b"%PDF-1.4 lixo", self.regras, avisos=avisos)
        self.assertEqual(len(avisos), 1)

    def test_tribunal_fora_do_ar_nao_derruba_os_outros(self):
        srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        orig, dm.time.sleep = dm.time.sleep, lambda s: None
        try:
            with tempfile.TemporaryDirectory() as d:
                cfg = Path(d, "c.json"); cfg.write_text(json.dumps(
                    {"tribunal": ["TJXX", "TRT9"], "saida": d, "clientes": ["João da Silva"]}))
                rc = dm.main(["--config", str(cfg), "--data", "2026-12-03"], base=f"http://127.0.0.1:{srv.server_port}")
                rel = Path(d, "2026-12-03.md").read_text(encoding="utf-8")
        finally:
            dm.time.sleep = orig; srv.shutdown()
        self.assertEqual(rc, 1); self.assertIn("pesquisa incompleta", rel); self.assertIn("**João da Silva**", rel)

if __name__ == "__main__": unittest.main()
