"""Modello (gradient boosting) senza guardare il futuro, confrontato con le gemelle pesate.
Ingredienti per ogni gara: solo dati noti il giorno della pubblicazione (gemelle, storia dello stesso ente, importo,
procedura, criterio, categoria, tipo di lavoro, regione, mese). Addestramento a finestra: per scegliere il mix si addestra
fino al 31/12/2024 e si prova sul 1o semestre 2025; per il verdetto si addestra fino al 30/06/2025 e si prova sul 2o semestre."""
import sys, numpy as np, pandas as pd, time
sys.path.insert(0, "tools/test_ribassi")
import modello as M
from backtest import df, rib
from sklearn.ensemble import HistGradientBoostingRegressor
ok = df.crit.isin(["prezzo", "oepv"]).values
idx = df.index[ok & (df.dp >= "2024-01-01").values].values
t0 = time.time()
X = M.matrice(idx); print("ingredienti", len(idx), f"{time.time()-t0:.0f}s", flush=True)
X.index = idx
X.to_pickle("/tmp/ml_X.pkl")
dpv = df.dp.values[idx]
cat = [c for c in X.columns if str(X[c].dtype) == "category"]
def fit(mask):
    m = HistGradientBoostingRegressor(loss="absolute_error", max_iter=500, learning_rate=0.04, max_leaf_nodes=31,
                                      min_samples_leaf=40, categorical_features=cat, random_state=0)
    return m.fit(X[mask], rib[idx][mask])
out = {}
for nome, tr_end, te_a, te_b in [("taratura", "2025-01-01", "2025-01-01", "2025-07-01"), ("verifica", "2025-07-01", "2025-07-01", "2026-12-31")]:
    tr = dpv < np.datetime64(tr_end); te = (dpv >= np.datetime64(te_a)) & (dpv < np.datetime64(te_b))
    m = fit(tr)
    out[nome] = pd.DataFrame({"i": idx[te], "ml": m.predict(X[te]), "g_med": X.g_med.values[te]})
    print(nome, "addestrate", tr.sum(), "provate", te.sum(), flush=True)
pd.to_pickle(out, "/tmp/ml_pred.pkl"); print("fatto")
