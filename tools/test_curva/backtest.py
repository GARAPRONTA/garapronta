"""Verifica sullo storico della curva 'a questo ribasso vinci X volte su 100' nelle gare CON esclusione automatica.
Gare verificate: soglia_verificate.txt (soglia pubblicata dalla piattaforma, ribasso vincente e numero offerte ANAC
coerenti). Per ogni gara: gemelle aggiudicate PRIMA della pubblicazione; per ogni gemella i (ribasso vincente W_i,
offerte n_i) un ribasso r vince se supera W_i e resta sotto la soglia: con n_i >= 5 la soglia è W_i + G, con G
(distanza soglia-vincitore) presa dalle altre gare verificate con offerte nella stessa fascia (lasciando fuori la gara
stessa). Esito vero: r vince se W < r < S."""
import sys, os, json, random, math, csv, gzip, collections
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "pipeline"))
os.chdir(os.path.join(os.path.dirname(__file__), "..", ".."))
import ribassi as rb
_o = rb.posizione
rb.posizione = lambda i, c, p, r: _o(c, "", p, r) if str(c).isdigit() else _o(i, c, p, r)
V = {}
for t in open("tools/test_curva/soglie_verificate.txt").read().strip().split(";"):
    c, s, m, me, sm = t.split("|")
    V[c] = float(s)
A = {x["cig"]: x for x in csv.DictReader(gzip.open("indici/esiti_lavori.csv.gz", "rt", encoding="utf-8"), delimiter=";") if x["cig"] in V}
def fascia(n):
    return 0 if n < 5 else 1 if n < 15 else 2 if n < 50 else 3
G = collections.defaultdict(list)
for c, x in A.items():
    n = int(float(x["offerte"] or 0)); G[fascia(n)].append((c, V[c] - float(x["rib"])))
def p_gap_oltre(d, f, escl):
    v = [g for c, g in G[f] if c != escl]
    return sum(1 for g in v if g > d) / len(v)
rb.carica()
righe = []
for c, x in A.items():
    dp = rb._data(x["data_pub"]); W = float(x["rib"]); S = V[c]
    s = rb.stima(x["cf"], x["provincia"], x["regione"], x["cat"], float(x["importo"]), "prezzo", rb._proc(x["procedura"]),
                 x["oggetto"], x.get("cod_cpv") or "", oggi=dp, comune=str(x.get("luogo_istat") or "").split(".")[0])
    if not s:
        continue
    d = s["_distrib"]; tot = sum(w for _, w, _ in d)
    d5 = [(wi, w, ni) for wi, w, ni in d if (ni or 0) >= 5]      # condizionato a "arrivano 5 o più offerte"
    if len(d5) < 5:
        continue
    t5 = sum(w for _, w, _ in d5)
    lo, hi = min(r for r, _, _ in d5) - 1, max(r for r, _, _ in d5) + 1
    grid = [round(lo + k * 0.05, 3) for k in range(int((hi - lo) / 0.05) + 1)]
    for r in grid:
        p = 0.0
        for wi, w, ni in d5:
            if r > wi:
                p += w / t5 * p_gap_oltre(r - wi, fascia(ni), c)
        righe.append((c, int(float(x["offerte"] or 0)), r, p, int(W < r < S)))
print("gare:", len({r[0] for r in righe}), "punti:", len(righe))
P = np.array([r[3] for r in righe]); Y = np.array([r[4] for r in righe])
for lo, hi in [(0, .02), (.02, .05), (.05, .1), (.1, .2), (.2, .35), (.35, .5), (.5, .7), (.7, 1.01)]:
    k = (P >= lo) & (P < hi)
    if k.sum():
        print(f"previsto {lo:.2f}-{hi:.2f}: {k.sum():5d} casi, previsto medio {P[k].mean():.3f}, vinto davvero {Y[k].mean():.3f}")
mx = collections.defaultdict(float); nn = {}
for c, n, r, p, y in righe:
    mx[c] = max(mx[c], p); nn[c] = n
for f in range(1, 4):
    v = [mx[c] for c in mx if fascia(nn[c]) == f]
    if v: print("fascia", f, "gare", len(v), "massima probabilità mediana", round(float(np.median(v)), 3))
json.dump(righe, open("tools/test_curva/backtest.json", "w"))
