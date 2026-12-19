"""STUDIO (19/12/2026): come rendere il ribasso previsto il più vicino possibile alla realtà.

Confronta, sulle stesse 2.000 gare del secondo semestre 2025 (mai viste in taratura, solo dati disponibili PRIMA della gara):
  1. vicine       = metodo in produzione dal 19/12 (gemelle stessa categoria, distanza in km)
  2. modello      = gradient boosting (scikit-learn) che usa come ingredienti: la stima delle gemelle, la storia dello
                    STESSO ENTE (ribasso mediano, offerte tipiche), le offerte tipiche delle gemelle, importo, procedura,
                    criterio, categoria, tipo di lavoro, PNRR, regione, mese
  3. oracolo_n    = il modello a cui si dice il NUMERO VERO di offerte (non si sa prima: serve a misurare quanto vale stimarlo)
Uscita: tools/test_ribassi/STUDIO_RIBASSI.md
Uso: python3 tools/test_ribassi/modello.py
"""
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, "tools/test_ribassi")
from backtest import df, A, da, rib, wq
import vicine as V
from sklearn.ensemble import HistGradientBoostingRegressor

P = json.load(open("tools/test_ribassi/best_vicine.json"))
noff = df.n.fillna(0).values
dp = df.dp.values.astype("datetime64[D]")


def gemelle(i):
    H = da < dp[i]
    base = H & (A["crit"] == A["crit"][i]) & (A["proc"] == A["proc"][i])
    m = base & (A["cat"] == A["cat"][i])
    if m.sum() < P["min"]:
        m = base
    idx = np.nonzero(m)[0]
    if len(idx) < 6:
        return [np.nan] * 7
    d = V.km(i, idx); d = np.where(np.isnan(d), P["km_ignoto"], d)
    pen = P["km"] * np.log1p(d / P["km0"]) - np.where(A["cf"][idx] == A["cf"][i], P["ente"], 0)
    pen += np.where(A["tipo"][idx] == A["tipo"][i], 0, P["tipo"])
    pen += np.where(A["cpv5"][idx] == A["cpv5"][i], 0, np.where(A["cpv3"][idx] == A["cpv3"][i], P["cpv"] / 2, P["cpv"]))
    pen += P["imp"] * np.abs(V.limp[idx] - V.limp[i]) + P["eta"] * np.clip((da[i] - da[idx]).astype(float) / 365, 0, None)
    k = min(P["k"], len(idx)); sel = np.argpartition(pen, k - 1)[:k]
    w = np.exp(-pen[sel]); r = rib[idx][sel]; n = noff[idx][sel]
    # stesso ente: storia
    e = np.nonzero(H & (A["cf"] == A["cf"][i]))[0]
    e_med = np.median(rib[e]) if len(e) >= 2 else np.nan
    e_n = np.median(noff[e][noff[e] > 0]) if (len(e) >= 2 and (noff[e] > 0).any()) else np.nan
    # stesso ente, stessa procedura
    ep = e[A["proc"][e] == A["proc"][i]] if len(e) else e
    ep_med = np.median(rib[ep]) if len(ep) >= 2 else np.nan
    return [wq(r, w, .5), wq(r, w, .25), wq(r, w, .75), np.median(n[n > 0]) if (n > 0).any() else np.nan, e_med, e_n, ep_med]


COLS = ["g_med", "g_p25", "g_p75", "g_n", "ente_med", "ente_n", "ente_proc_med"]


def matrice(idx, con_n=False):
    G = np.array([gemelle(i) for i in idx])
    X = pd.DataFrame(G, columns=COLS)
    X["limp"] = V.limp[idx]
    for c in ["proc", "crit", "cat", "tipo"]:
        X[c] = pd.Categorical(df[c].values[idx], categories=sorted(df[c].dropna().unique()))
    X["reg"] = pd.Categorical(df["regione"].fillna("").values[idx], categories=sorted(df["regione"].fillna("").unique()))
    # PNRR escluso: per le gare nuove non si conosce in modo affidabile
    X["mese"] = (dp[idx].astype("datetime64[M]").astype(int) % 12)
    if con_n:
        X["n_vero"] = noff[idx]
    return X


def misura(pred, vero, lo=None, hi=None):
    e = np.abs(pred - vero)
    out = {"n": len(e), "errore_medio": round(e.mean(), 2), "errore_mediano": round(np.median(e), 2),
           "entro_3": round((e <= 3).mean() * 100, 1), "entro_5": round((e <= 5).mean() * 100, 1)}
    if lo is not None:
        out["dentro_intervallo"] = round(((vero >= lo) & (vero <= hi)).mean() * 100, 1)
    return out


if __name__ == "__main__":
    ok = df.crit.isin(["prezzo", "oepv"]).values
    rng = np.random.default_rng(5)
    tr_pool = df.index[ok & (df.dp >= "2024-01-01").values & (df.dp < "2025-07-01").values].values
    train = rng.choice(tr_pool, 6000, replace=False)
    rng = np.random.default_rng(11)
    t = df.index[(df.dp >= "2025-07-01") & df.crit.isin(["prezzo", "oepv"])].values
    test = rng.choice(t, 2000, replace=False)          # stesse gare della verifica di vicine.py
    print("ingredienti...", flush=True)
    Xtr, Xte = matrice(train), matrice(test)
    ytr, yte = rib[train], rib[test]
    cat = [c for c in Xtr.columns if str(Xtr[c].dtype) == "category"]
    res = {}
    res["vicine (produzione)"] = misura(Xte.g_med.values, yte, Xte.g_p25.values, Xte.g_p75.values)
    mods = {}
    for q, nome in [(0.5, "med"), (0.25, "p25"), (0.75, "p75")]:
        m = HistGradientBoostingRegressor(loss="quantile" if q != 0.5 else "absolute_error", quantile=q if q != 0.5 else None,
                                          max_iter=400, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=40,
                                          categorical_features=cat, random_state=0)
        mods[nome] = m.fit(Xtr, ytr)
    pm = mods["med"].predict(Xte)
    res["modello"] = misura(pm, yte, mods["p25"].predict(Xte), mods["p75"].predict(Xte))
    # oracolo: numero di offerte vero
    Xtr2, Xte2 = Xtr.copy(), Xte.copy()
    Xtr2["n_vero"], Xte2["n_vero"] = noff[train], noff[test]
    mo = HistGradientBoostingRegressor(loss="absolute_error", max_iter=400, learning_rate=0.05, min_samples_leaf=40,
                                       categorical_features=cat, random_state=0).fit(Xtr2, ytr)
    po = mo.predict(Xte2)
    res["oracolo (numero di offerte noto)"] = misura(po, yte)
    righe = ["# Studio: ribasso previsto più vicino alla realtà (19/12/2026)", "",
             "Test: 2.000 gare del secondo semestre 2025 (prezzo più basso e offerta più vantaggiosa), previste usando solo",
             "quello che si sapeva PRIMA della gara. Modello addestrato su 6.000 gare gen. 2024 - giu. 2025.", "",
             "| Metodo | errore medio | errore mediano | entro ±3 punti | entro ±5 punti | ribasso vero nell'intervallo |",
             "|---|---:|---:|---:|---:|---:|"]
    for k, v in res.items():
        righe.append(f"| {k} | {v['errore_medio']} | {v['errore_mediano']} | {v['entro_3']}% | {v['entro_5']}% | "
                     f"{str(v.get('dentro_intervallo', '–')) + ('%' if 'dentro_intervallo' in v else '')} |")
    seg = np.array([f"{df.crit[i]}/{df.proc[i]}" for i in test])
    righe += ["", "## Per tipo di gara (errore medio)", "", "| Tipo | gare | vicine | modello | oracolo |", "|---|---:|---:|---:|---:|"]
    for s in ["prezzo/aperta", "prezzo/negoziata", "oepv/aperta", "oepv/negoziata", "prezzo/altro"]:
        k = seg == s
        if k.sum() >= 20:
            righe.append(f"| {s} | {k.sum()} | {np.abs(Xte.g_med.values[k] - yte[k]).mean():.2f} | "
                         f"{np.abs(pm[k] - yte[k]).mean():.2f} | {np.abs(po[k] - yte[k]).mean():.2f} |")
    nb = pd.cut(noff[test], [0, 1, 2, 4, 9, 19, 1e6], labels=["1", "2", "3-4", "5-9", "10-19", "20+"])
    righe += ["", "## Per numero di offerte arrivate (errore medio del modello)", "", "| offerte | gare | errore medio |", "|---|---:|---:|"]
    for b in nb.categories:
        k = np.asarray(nb == b)
        if k.sum():
            righe.append(f"| {b} | {k.sum()} | {np.abs(pm[k] - yte[k]).mean():.2f} |")
    open("tools/test_ribassi/STUDIO_RIBASSI.md", "w").write("\n".join(righe) + "\n")
    print("\n".join(righe))
