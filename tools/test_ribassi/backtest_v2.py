"""BACKTEST SENZA GUARDARE IL FUTURO (21/12/2026, richiesta di Pierfranco).

Domanda: qual è il modo migliore per dire a un'impresa "su gare come questa il ribasso di aggiudicazione è stato X%"?
Regola: per ogni gara si usa SOLO cio che era noto il giorno in cui la gara e stata pubblicata: le gare gia aggiudicate
(data di aggiudicazione ANAC precedente alla pubblicazione). Si confronta il valore con il ribasso vero di aggiudicazione.
Scelta dei parametri sul 1o semestre 2025, verdetto sul 2o semestre 2025 (gare mai usate per scegliere).
Uso (dalla cartella del repository): python3 tools/test_ribassi/backtest_v2.py
"""
import json, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, "tools/test_ribassi")
from backtest import df, A, da, rib, wq
import vicine as V

P = json.load(open("tools/test_ribassi/best_vicine.json"))
dp = df.dp.values.astype("datetime64[D]")
limp = V.limp
KS = [5, 10, 15, 20, 30, 50]


def ranking(i):
    """Restituisce per la gara i due elenchi ordinati di gare passate (indici) e i pesi del metodo in produzione."""
    H = da < dp[i]
    base = H & (A["crit"] == A["crit"][i]) & (A["proc"] == A["proc"][i])
    out = {}
    # 1) produzione: gemelle pesate (stessa categoria se >= min, distanza in km, ente, tipo, cpv, importo, eta)
    m = base & (A["cat"] == A["cat"][i])
    if m.sum() < P["min"]:
        m = base
    idx = np.nonzero(m)[0]
    if len(idx) < 5:
        return None
    d = V.km(i, idx); d = np.where(np.isnan(d), P["km_ignoto"], d)
    age = np.clip((da[i] - da[idx]).astype(float) / 365, 0, None)
    pen = P["km"] * np.log1p(d / P["km0"]) - np.where(A["cf"][idx] == A["cf"][i], P["ente"], 0)
    pen += np.where(A["tipo"][idx] == A["tipo"][i], 0, P["tipo"])
    pen += np.where(A["cpv5"][idx] == A["cpv5"][i], 0, np.where(A["cpv3"][idx] == A["cpv3"][i], P["cpv"] / 2, P["cpv"]))
    pen += P["imp"] * np.abs(limp[idx] - limp[i]) + P["eta"] * age
    o = np.argsort(pen)[:max(KS)]
    out["pesate"] = (idx[o], np.exp(-pen[o]))
    # 2) filtri netti come li direbbe un'impresa: stessa SOA, importo simile, stesso tipo di lavoro, poi le piu vicine
    rr = 10 ** (limp - limp[i])
    for nome, extra in [("netti", None)]:
        passi = [(A["cat"] == A["cat"][i]) & (rr >= .5) & (rr <= 2) & (A["tipo"] == A["tipo"][i]),
                 (A["cat"] == A["cat"][i]) & (rr >= .5) & (rr <= 2),
                 (A["cat"] == A["cat"][i]) & (rr >= 1 / 3) & (rr <= 3),
                 (A["cat"] == A["cat"][i]), np.ones(len(rr), bool)]
        for lv, ps in enumerate(passi):
            j = np.nonzero(base & ps)[0]
            if len(j) >= 20 or lv == len(passi) - 1:
                break
        if len(j) < 5:
            return None
        dj = V.km(i, j); dj = np.where(np.isnan(dj), P["km_ignoto"], dj)
        sc = np.log1p(dj / 20.0) + 0.4 * np.clip((da[i] - da[j]).astype(float) / 365, 0, None)
        o = np.argsort(sc)[:max(KS)]
        out[nome] = (j[o], np.ones(len(o)), lv)
        # 2b) stessi filtri ma solo gare degli ultimi 12 mesi
        j2 = j[(da[i] - da[j]).astype(int) <= 365]
        if len(j2) >= 5:
            dj2 = V.km(i, j2); dj2 = np.where(np.isnan(dj2), P["km_ignoto"], dj2)
            o2 = np.argsort(dj2)[:max(KS)]
            out["netti12"] = (j2[o2], np.ones(len(o2)), lv)
    return out


def stats(sel, w):
    r = rib[sel]
    res = {}
    for k in KS:
        if len(r) < min(k, 5):
            continue
        rk, wk = r[:k], w[:k]
        res[f"media{k}"] = rk.mean()
        res[f"mediana{k}"] = np.median(rk)
        lo, hi = np.percentile(rk, [20, 80]); z = rk[(rk >= lo) & (rk <= hi)]
        res[f"tronc{k}"] = z.mean() if len(z) else rk.mean()
        res[f"medpes{k}"] = wq(rk, wk, .5)
        res[f"p25_{k}"], res[f"p75_{k}"] = np.percentile(rk, 25), np.percentile(rk, 75)
        res[f"p10_{k}"], res[f"p90_{k}"] = np.percentile(rk, 10), np.percentile(rk, 90)
    return res


def calcola(idx):
    righe = []
    t0 = time.time()
    for n, i in enumerate(idx):
        R = ranking(i)
        if R is None:
            continue
        row = {"i": i, "vero": rib[i], "seg": f"{A['crit'][i]}/{A['proc'][i]}", "n_off": df.n.values[i]}
        for nome, v in R.items():
            for k2, x in stats(v[0], v[1]).items():
                row[f"{nome}.{k2}"] = x
            if len(v) > 2:
                row[f"{nome}.livello"] = v[2]
        # riferimenti semplici
        H = da < dp[i]
        b = H & (A["crit"] == A["crit"][i]) & (A["proc"] == A["proc"][i])
        row["base.tutte_italia"] = np.median(rib[b])
        e = np.nonzero(b & (A["cf"] == A["cf"][i]))[0]
        if len(e):
            row["base.ultima_ente"] = rib[e[np.argmax(da[e])]]
        righe.append(row)
        if n % 1000 == 0:
            print(f"  {n}/{len(idx)} {time.time()-t0:.0f}s", flush=True)
    return pd.DataFrame(righe)


if __name__ == "__main__":
    ok = df.crit.isin(["prezzo", "oepv"]).values
    tune = df.index[ok & (df.dp >= "2025-01-01").values & (df.dp < "2025-07-01").values].values
    test = df.index[ok & (df.dp >= "2025-07-01").values].values
    print("gare taratura", len(tune), "gare verifica", len(test), flush=True)
    T = calcola(tune); T.to_pickle("/tmp/bt_tune.pkl")
    V2 = calcola(test); V2.to_pickle("/tmp/bt_test.pkl")
    print("fatto", flush=True)
