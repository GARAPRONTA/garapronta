"""Divide indici/imprese.json.gz in piccoli file per il sito: g/imp/<prime 3 cifre della partita IVA>.json.
La home li legge quando un'impresa scrive la sua partita IVA. Solo dati d'impresa pubblici (ANAC)."""
import gzip, json, os, shutil
src = "indici/imprese.json.gz"
if not os.path.exists(src):
    raise SystemExit("manca " + src)
d = json.load(gzip.open(src, "rt"))
shutil.rmtree("g/imp", ignore_errors=True)
os.makedirs("g/imp", exist_ok=True)
gruppi = {}
for cf, x in d["imprese"].items():
    gruppi.setdefault(cf[:3], {})[cf] = x
for k, v in gruppi.items():
    json.dump({"generato": d["generato"], "imprese": v}, open(f"g/imp/{k}.json", "w"), ensure_ascii=False, separators=(",", ":"))
print("file", len(gruppi), "imprese", len(d["imprese"]))
