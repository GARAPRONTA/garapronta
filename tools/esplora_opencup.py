"""Esplora gli open data OpenCUP (CC-BY): trova i file, scarica Progetti e Localizzazione, stampa colonne ed esempi.
Scrive docs/diag/opencup.txt. Gira su GitHub Actions (disco e banda sufficienti)."""
import csv
import io
import os
import re
import sys
import urllib.parse
import urllib.request
import zipfile

UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) open data OpenCUP"}
out = []
os.makedirs("/tmp/oc", exist_ok=True)


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    out.append(s)


def get(url, n=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read(n) if n else r.read()


PAG = "https://www.opencup.gov.it/portale/web/opencup/accesso-agli-open-data"
try:
    t = get(PAG).decode("utf-8", "replace")
except Exception as ex:
    log("pagina non letta", ex)
    t = ""
links = sorted(set(re.findall(r'''href=["']([^"']+)["']''', t)))
zips = []
for l in links:
    if re.search(r"zip|download|opendata|csv", l, re.I):
        u = urllib.parse.urljoin(PAG, l.replace("&amp;", "&"))
        log("LINK", u)
        if re.search(r"\.zip|download", u, re.I):
            zips.append(u)
txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", t, flags=re.S)))
i = txt.find("Progetti")
log("TESTO", txt[max(0, i - 600):i + 1500])


def scarica(u, nome):
    p = f"/tmp/oc/{nome}"
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=600) as r, open(p, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        log("SCARICATO", nome, os.path.getsize(p))
        return p
    except Exception as ex:
        log("ERRORE download", u, ex)
        return None


def guarda(p):
    try:
        z = zipfile.ZipFile(p)
    except Exception as ex:
        log("zip?", ex)
        return
    for zi in z.infolist()[:40]:
        log("  FILE", zi.filename, zi.file_size)
    for zi in z.infolist()[:3]:
        if zi.filename.lower().endswith((".csv", ".txt")):
            with z.open(zi) as f:
                testa = io.TextIOWrapper(f, encoding="utf-8", errors="replace")
                righe = [next(testa) for _ in range(6)]
            sep = ";" if righe[0].count(";") > righe[0].count(",") else ("|" if "|" in righe[0] else ",")
            cols = next(csv.reader([righe[0]], delimiter=sep))
            log(f"  COLONNE {zi.filename} ({len(cols)}, sep {sep!r}):")
            for c in cols:
                log("     -", c)
            for r in righe[1:4]:
                v = next(csv.reader([r], delimiter=sep))
                log("  ESEMPIO", " | ".join(f"{a}={b}" for a, b in zip(cols, v) if b)[:2500])


for u in zips:
    nome = re.sub(r"[^A-Za-z0-9._-]", "_", urllib.parse.unquote(u.rsplit("/", 1)[-1]))[:80] or "file.zip"
    if not re.search(r"progett|localizz|soggett", u + nome, re.I):
        continue
    p = scarica(u, nome if nome.endswith(".zip") else nome + ".zip")
    if p:
        guarda(p)

os.makedirs("docs/diag", exist_ok=True)
open("docs/diag/opencup.txt", "w").write("\n".join(out))
