"""Costruisce indici/curva_vittoria.json per la curva 'a questo ribasso vinci X volte su 100'.
Ingressi: tools/test_curva/pit.json (pit.py), backtest.json (backtest.py), soglie_verificate.txt + esiti ANAC."""
import json, csv, gzip, os, random
import numpy as np
from sklearn.isotonic import IsotonicRegression
os.chdir(os.path.join(os.path.dirname(__file__), "..", ".."))
random.seed(1)
o = json.load(open("tools/test_curva/pit.json"))
pit_tutte = sorted(x["pit"] for x in o)
pit4 = []
for x in o:
    if 0 < x["n"] < 5:
        d4 = [(r, w) for r, w, n in x["d"] if n and n < 5]
        if len(d4) >= 5:
            t = sum(w for _, w in d4)
            pit4.append(sum(w for r, w in d4 if r < x["rib"]) / t + random.random() * sum(w for r, w in d4 if r == x["rib"]) / t)
k = np.linspace(0, 1, 21)
mappa = lambda v: [round(float((np.array(v) < q).mean()), 4) for q in k]
V = {t.split("|")[0]: float(t.split("|")[1]) for t in open("tools/test_curva/soglie_verificate.txt").read().strip().split(";")}
gap = {"1": [], "2": [], "3": []}
for x in csv.DictReader(gzip.open("indici/esiti_lavori.csv.gz", "rt", encoding="utf-8"), delimiter=";"):
    if x["cig"] in V:
        n = int(float(x["offerte"] or 0))
        gap["1" if n < 15 else "2" if n < 50 else "3"].append(round(V[x["cig"]] - float(x["rib"]), 5))
R = json.load(open("tools/test_curva/backtest.json"))
cnt = {}
for r in R:
    cnt[r[0]] = cnt.get(r[0], 0) + 1
iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit([r[3] for r in R], [r[4] for r in R], sample_weight=[1 / cnt[r[0]] for r in R])
xs = np.linspace(0, 1, 41)
ys = [min(0.09, round(float(v), 4)) for v in iso.predict(xs)]   # sopra 0,09 i casi sono pochissimi e fuori campione non reggono
json.dump({"nodi": [round(float(q), 3) for q in k], "pit_tutte": mappa(pit_tutte), "pit_meno5": mappa(pit4),
           "gap": {f: sorted(v) for f, v in gap.items()}, "iso_x": [round(float(v), 3) for v in xs], "iso_y": ys,
           "fonte": {"gare_pit": len(pit_tutte), "gare_pit_meno5": len(pit4), "gare_soglia_verificate": len(V)},
           "costruito": "2026-12-21"}, open("indici/curva_vittoria.json", "w"))
print({f: len(v) for f, v in gap.items()}, len(pit_tutte), len(pit4))
