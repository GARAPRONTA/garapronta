"""ADDESTRAMENTO del modello dei ribassi per la produzione (19/12/2026).

A. VERIFICA onesta: addestro su gare pubblicate prima del 1/7/2025, taro l'intervallo su metà delle gare del secondo
   semestre 2025 e misuro su L'ALTRA metà (mai vista): errore e quante volte il ribasso vero sta nell'intervallo 80%.
B. PRODUZIONE: riaddestro su tutto lo storico e salvo indici/modello_ribassi.pkl con la taratura dell'intervallo trovata in A.
Intervallo: quantili 10%-90% del modello, allargati per tipo di gara (procedura) con la calibrazione "conforme"
(si allarga finché, sulle gare di taratura, il ribasso vero ci cade dentro 80 volte su 100).
Uso: python3 tools/test_ribassi/addestra.py   (circa 15 minuti)
"""
import json, pickle, sys
import numpy as np, pandas as pd, sklearn
sys.path.insert(0, "tools/test_ribassi")
import modello as M
from backtest import df, rib
from sklearn.ensemble import HistGradientBoostingRegressor

ok = df.crit.isin(["prezzo", "oepv"]).values & (df.dp >= "2023-07-01").values
rng = np.random.default_rng(7)
pool = df.index[ok].values
sample = np.sort(rng.choice(pool, min(16000, len(pool)), replace=False))
print(f"ingredienti per {len(sample)} gare...", flush=True)
X = M.matrice(sample)
y = rib[sample]
X.to_pickle("tools/test_ribassi/X_addestra.pkl")
dpv = df.dp.values[sample]
CAT = [c for c in X.columns if str(X[c].dtype) == "category"]


def allena(Xa, ya):
    out = {}
    for nome, q in (("med", None), ("q10", 0.10), ("q90", 0.90)):
        m = HistGradientBoostingRegressor(loss="absolute_error" if q is None else "quantile", quantile=q, max_iter=400,
                                          learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=40,
                                          categorical_features=CAT, random_state=0)
        out[nome] = m.fit(Xa, ya)
    return out


tr = dpv < np.datetime64("2025-07-01")
h2 = np.nonzero(~tr)[0]
rng2 = np.random.default_rng(3); rng2.shuffle(h2)
cal, test = h2[: len(h2) // 2], h2[len(h2) // 2:]
mods = allena(X[tr], y[tr])
proc = df.proc.values[sample]


def offset(idx):
    lo, hi = mods["q10"].predict(X.iloc[idx]), mods["q90"].predict(X.iloc[idx])
    e = np.maximum(lo - y[idx], y[idx] - hi)
    return float(np.quantile(e, 0.80 * (1 + 1 / len(idx))))


OFF = {p: offset(cal[proc[cal] == p]) for p in ["aperta", "negoziata"] if (proc[cal] == p).sum() >= 50}
OFF["_"] = offset(cal)
pm = mods["med"].predict(X.iloc[test])
lo = mods["q10"].predict(X.iloc[test]) - np.array([OFF.get(p, OFF["_"]) for p in proc[test]])
hi = mods["q90"].predict(X.iloc[test]) + np.array([OFF.get(p, OFF["_"]) for p in proc[test]])
yt = y[test]
gm = X.g_med.values[test]
risultato = {"gare_verifica": int(len(test)),
             "gemelle_errore_medio": round(float(np.nanmean(np.abs(gm - yt))), 2),
             "modello_errore_medio": round(float(np.abs(pm - yt).mean()), 2),
             "modello_errore_mediano": round(float(np.median(np.abs(pm - yt))), 2),
             "intervallo_80_copertura": round(float(((yt >= lo) & (yt <= hi)).mean() * 100), 1),
             "intervallo_80_larghezza_mediana": round(float(np.median(hi - lo)), 1),
             "per_procedura": {}}
for p in ["aperta", "negoziata"]:
    k = proc[test] == p
    for c in ["prezzo", "oepv"]:
        kk = k & (df.crit.values[sample][test] == c)
        if kk.sum() >= 20:
            risultato["per_procedura"][f"{c}/{p}"] = {
                "gare": int(kk.sum()), "gemelle": round(float(np.nanmean(np.abs(gm[kk] - yt[kk]))), 2),
                "modello": round(float(np.abs(pm[kk] - yt[kk]).mean()), 2),
                "copertura_80": round(float(((yt[kk] >= lo[kk]) & (yt[kk] <= hi[kk])).mean() * 100), 1),
                "larghezza": round(float(np.median(hi[kk] - lo[kk])), 1)}
print(json.dumps(risultato, indent=1), flush=True)
json.dump(risultato, open("tools/test_ribassi/verifica_modello.json", "w"), indent=1)
# B. produzione: tutto lo storico
finali = allena(X, y)
pacchetto = {"modelli": finali, "colonne": list(X.columns),
             "categorie": {c: list(X[c].cat.categories) for c in CAT}, "offset_80": OFF,
             "sklearn": sklearn.__version__, "verifica": risultato, "addestrato": str(pd.Timestamp.now().date()),
             "gare": int(len(sample)), "pesi_gemelle": M.P}
pickle.dump(pacchetto, open("indici/modello_ribassi.pkl", "wb"))
print("salvato indici/modello_ribassi.pkl", flush=True)
