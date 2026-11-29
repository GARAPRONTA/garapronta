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


# giro 2: file per area geografica (aggiornati) e il più piccolo (Isole) per vedere colonne e date
import subprocess
AREE = ["isole", "nord-est", "nord-ovest", "centro", "sud", "complessivo"]
for ar in AREE:
    u = f"https://www.opencup.gov.it/portale/web/opencup/dettaglio-opendata-{ar}"
    try:
        t = get(u).decode("utf-8", "replace")
    except Exception as ex:
        log("ERRORE", u, ex)
        continue
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", t, flags=re.S)))
    m = re.search(r"Dati aggiornati al:?\s*([\d-]{10})", txt)
    log("AREA", ar, "aggiornati al", m.group(1) if m else "?")
    for l in sorted(set(re.findall(r'''href=["']([^"']+\.zip[^"']*)["']''', t))):
        log("   ZIP", urllib.parse.urljoin(u, l.replace("&amp;", "&")))
        if ar == "isole" and "Csv" in l:
            p = scarica(urllib.parse.urljoin(u, l.replace("&amp;", "&")), "isole.zip")
            if p:
                guarda(p)
                z = zipfile.ZipFile(p)
                n = [x for x in z.namelist() if x.lower().endswith(".csv")][0]
                z.extract(n, "/tmp/oc")
                import duckdb
                con = duckdb.connect()
                f = f"/tmp/oc/{n}"
                rel = con.execute(f"SELECT * FROM read_csv_auto('{f}', delim=';', header=true, all_varchar=true, ignore_errors=true) LIMIT 1")
                cols = [d[0] for d in rel.description]
                log("   COLONNE AREA", cols)
                q = lambda sql: con.execute(sql.replace("T", f"read_csv_auto('{f}', delim=';', header=true, all_varchar=true, ignore_errors=true)")).fetchall()
                cn = next((c for c in cols if "NATURA" in c.upper() and "COD" not in c.upper()), None)
                cd = next((c for c in cols if "GENERAZIONE" in c.upper()), None)
                log("   righe", q("SELECT count(*) FROM T"))
                if cn:
                    log("   nature", q(f'SELECT "{cn}", count(*) FROM T GROUP BY 1 ORDER BY 2 DESC LIMIT 12'))
                if cd:
                    log("   date max", q(f'SELECT max("{cd}"), min("{cd}") FROM T'))
                    log("   date esempi", q(f'SELECT "{cd}" FROM T LIMIT 5'))
                for c in cols:
                    if re.search(r"STATO|SETTORE|SOTTOSETTORE|TIPOLOGIA|CATEGORIA", c, re.I):
                        log(f"   valori {c}", q(f'SELECT "{c}", count(*) FROM T GROUP BY 1 ORDER BY 2 DESC LIMIT 40'))

os.makedirs("docs/diag", exist_ok=True)
open("docs/diag/opencup.txt", "w").write("\n".join(out))
