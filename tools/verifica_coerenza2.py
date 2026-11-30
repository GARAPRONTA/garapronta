"""Controlla un file coerenza2/AAAA/MM/GG.json: per ogni gara dice quali punti reggono e quali verrebbero scartati.
Uso: python3 tools/verifica_coerenza2.py coerenza2/2026/11/24.json"""
import glob, gzip, json, sys
sys.path.insert(0, "pipeline")
import coerenza as co

f = sys.argv[1]
giorno = f.split("coerenza2/")[1][:10]
for cig, r in json.load(open(f)).items():
    testi = []
    for p in glob.glob(f"testi/{giorno}/{cig}/*.json.gz") or glob.glob(f"testi/*/*/*/{cig}/*.json.gz"):
        testi += [(d.get("nome", ""), d.get("tipo", ""), d.get("testo") or "") for d in json.load(gzip.open(p, "rt"))]
    for k in ("ok", "chiarire"):
        for x in r.get(k) or []:
            v = co.verifica_fase2({k: [x]}, testi)
            print("OK     " if not v["scartati"] else "SCARTA ", cig, k, (x.get("titolo") or x.get("testo"))[:80])
            if v["scartati"]:
                for c in x.get("citazioni") or []:
                    print("         citazione:", c.get("doc"), "|", c.get("testo"))
