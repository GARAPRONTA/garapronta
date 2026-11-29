"""Sul server italiano: esiste il dataset ANAC dei CUP collegati ai CIG? Colonne, righe, date."""
import os, sys, urllib.request, zipfile, io
B = "https://dati.anticorruzione.it/opendata/download/dataset"
UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) open data"}
out = []
def log(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); out.append(s)
for p in ("cup/filesystem/cup_csv.zip", "cup/filesystem/cup_json.zip", "cig-cup/filesystem/cig-cup_csv.zip"):
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{B}/{p}", headers=UA), timeout=600) as r:
            b = r.read()
        log("OK", p, len(b))
        z = zipfile.ZipFile(io.BytesIO(b))
        for n in z.namelist():
            log("  FILE", n, z.getinfo(n).file_size)
            if n.endswith(".csv"):
                with z.open(n) as f:
                    t = io.TextIOWrapper(f, encoding="utf-8", errors="replace")
                    for i in range(5):
                        log("   ", next(t).strip()[:400])
                    k = 5 + sum(1 for _ in t)
                log("  righe", k)
        open("/opt/garapronta/anac/cup_csv.zip", "wb").write(b) if p.startswith("cup/") and p.endswith("csv.zip") else None
        break
    except Exception as ex:
        log("NO", p, type(ex).__name__, str(ex)[:150])
open("/opt/garapronta/diag_cupanac.txt", "w").write("\n".join(out))
