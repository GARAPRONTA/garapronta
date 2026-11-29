"""Diagnosi: gli avvisi PVL contengono il CUP? (gira su GitHub). Scrive docs/diag/cup_pvl.txt"""
import json, os, sys, collections
sys.path.insert(0, "pipeline")
import garapronta as g
out = []
for giorno in ("25/11/2026", "10/06/2026"):
    raw = g.scarica(giorno)
    chiavi = collections.Counter()
    esempi = []
    def giro(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if "cup" in k.lower():
                    chiavi[path + "/" + k] += 1
                    if len(esempi) < 8 and v:
                        esempi.append((path + "/" + k, str(v)[:80]))
                giro(v, path + "/" + k)
        elif isinstance(o, list):
            for v in o:
                giro(v, path + "[]")
    for a in raw:
        giro(a)
    out.append(f"{giorno}: {len(raw)} avvisi; chiavi con 'cup': {chiavi.most_common(10)}; esempi {esempi}")
    print(out[-1], flush=True)
os.makedirs("docs/diag", exist_ok=True)
open("docs/diag/cup_pvl.txt", "w").write("\n".join(out))
