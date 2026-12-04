#!/usr/bin/env python3
"""Baixa o caderno do diário do dia (API oficial do PJe) e busca clientes, advogado e teses por regex.

Uso:  python3 diario_monitor.py [--data AAAA-MM-DD] [--config config.json]
Só biblioteca padrão. Um download por dia, busca local: custo zero de tokens.
"""
import argparse, io, json, re, shutil, subprocess, sys, tempfile, time, unicodedata, zipfile
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "https://comunicaapi.pje.jus.br"


def norm(s: str) -> str:
    """Maiúsculas e sem acento: 'João' casa com 'JOAO'."""
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").upper()


def regex_nome(nome: str) -> str:
    """Gera regex tolerante para um nome: ignora acento/caixa, aceita espaços, vírgulas e quebras entre as partes."""
    partes = [re.escape(p) for p in norm(nome).split()]
    return r"\b" + r"[\s,.\-]+".join(partes) + r"\b"


def regex_oab(uf: str, numero: str) -> str:
    n = re.sub(r"\D", "", numero).lstrip("0")
    return rf"OAB\W{{0,4}}{uf.upper()}\W{{0,4}}0*{n[:-3]}\.?{n[-3:]}\b" if len(n) > 3 else rf"OAB\W{{0,4}}{uf.upper()}\W{{0,4}}0*{n}\b"


def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def compilar(cfg: dict) -> list[tuple[str, str, re.Pattern]]:
    regras = []
    for nome in cfg.get("clientes", []):
        regras.append(("cliente", nome, re.compile(regex_nome(nome))))
    for adv in cfg.get("advogados", []):
        regras.append(("advogado", adv["nome"], re.compile(regex_nome(adv["nome"]))))
        for oab in adv.get("oab", []):
            regras.append(("advogado", f"OAB/{oab['uf']} {oab['numero']}", re.compile(regex_oab(oab["uf"], oab["numero"]))))
    for nome, rx in cfg.get("teses", {}).items():
        regras.append(("tese", nome, re.compile(sem_acento(rx), re.I)))  # texto é normalizado; regex só perde acento
    for rx in cfg.get("regex_extra", []):
        regras.append(("extra", rx, re.compile(sem_acento(rx), re.I)))
    return regras


def http(url: str, tentativas: int = 4) -> bytes:
    for i in range(tentativas):
        try:
            with urlopen(Request(url, headers={"User-Agent": "diario-monitor/1.0"}), timeout=120) as r:
                return r.read()
        except Exception as e:
            if i == tentativas - 1:
                raise
            time.sleep(2 ** i)


def achar_url(obj):
    """O endpoint devolve JSON apontando para o arquivo do caderno; procura a primeira URL http(s) em qualquer campo."""
    if isinstance(obj, str) and obj.startswith("http"):
        return obj
    for v in (obj.values() if isinstance(obj, dict) else obj if isinstance(obj, list) else []):
        if (u := achar_url(v)):
            return u
    return None


def baixar_caderno(tribunal: str, dia: str, meio: str, base: str = BASE) -> bytes:
    meta = http(f"{base}/api/v1/caderno/{tribunal}/{dia}/{meio}")
    try:
        url = achar_url(json.loads(meta))
    except ValueError:
        return meta  # a API já devolveu o arquivo direto
    if not url:
        raise RuntimeError(f"Resposta sem URL de download (caderno ainda não publicado?): {meta[:300]!r}")
    return http(url)


def textos(blob: bytes):
    """Gera (nome, texto) de cada arquivo do caderno (zip, json, txt, html, xml ou pdf)."""
    if blob[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            for n in z.namelist():
                if not n.endswith("/"):
                    yield from textos_arquivo(n, z.read(n))
    else:
        yield from textos_arquivo("caderno", blob)


def textos_arquivo(nome: str, dados: bytes):
    if dados[:4] == b"%PDF":
        if not shutil.which("pdftotext"):
            print(f"AVISO: {nome} é PDF e 'pdftotext' (poppler-utils) não está instalado; ignorado.", file=sys.stderr)
            return
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(dados); f.flush()
            yield nome, subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True).stdout
    else:
        t = dados.decode("utf-8", "replace")
        yield nome, re.sub(r"<[^>]+>", " ", t) if t.lstrip().startswith("<") else t


def buscar(blob: bytes, regras, contexto: int = 250):
    achados = []
    for nome, txt in textos(blob):
        n = norm(txt)
        # norm() preserva o tamanho na maioria dos casos; se mudar, o recorte usa o texto normalizado
        base = txt if len(n) == len(txt) else n
        for tipo, rotulo, rx in regras:
            for m in rx.finditer(n):
                a, b = max(0, m.start() - contexto), min(len(base), m.end() + contexto)
                achados.append({"tipo": tipo, "regra": rotulo, "arquivo": nome, "trecho": re.sub(r"\s+", " ", base[a:b]).strip()})
    return achados


def relatorio(achados, dia, tribunal) -> str:
    out = [f"# Diário {tribunal} — {dia}", f"{len(achados)} ocorrência(s).", ""]
    for tipo in ("cliente", "advogado", "tese", "extra"):
        grupo = [a for a in achados if a["tipo"] == tipo]
        if grupo:
            out.append(f"## {tipo.capitalize()}s ({len(grupo)})")
            for a in grupo:
                out += [f"- **{a['regra']}** [{a['arquivo']}]", f"  > {a['trecho']}"]
            out.append("")
    return "\n".join(out)


def main(argv=None, base=BASE):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(Path(__file__).with_name("config.json")))
    ap.add_argument("--data", help="AAAA-MM-DD (padrão: ontem; use --hoje para o de hoje)")
    ap.add_argument("--hoje", action="store_true")
    a = ap.parse_args(argv)
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    dia = a.data or str(date.today() if a.hoje else date.today() - timedelta(days=1))
    regras = compilar(cfg)
    blob = baixar_caderno(cfg["tribunal"], dia, cfg.get("meio", "D"), base)
    achados = buscar(blob, regras)
    pasta = Path(cfg.get("saida", "relatorios")); pasta.mkdir(parents=True, exist_ok=True)
    rel = relatorio(achados, dia, cfg["tribunal"])
    (pasta / f"{dia}.md").write_text(rel, encoding="utf-8")
    print(rel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
