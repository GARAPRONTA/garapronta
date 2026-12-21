"""RICERCA DEL METODO MIGLIORE (21/12/2026): stesso vincolo di trasparenza (numero = statistica delle K gare elencate),
pesi di somiglianza ritarati per QUESTO numero, per procedura. Solo gare aggiudicate prima della pubblicazione.
Taratura 1o semestre 2025, verdetto 2o semestre 2025 con intervallo di confidenza (bootstrap)."""
import sys, json, numpy as np, pandas as pd, time, itertools
sys.path.insert(0, "tools/test_ribassi")
from backtest import df, A, da, rib
import vicine as V
dp = df.dp.values.astype("datetime64[D]"); limp = V.limp
ok = df.crit.isin(["prezzo", "oepv"]).values
def prep(idx):
    """Per ogni gara: pool (stessa procedura+criterio, aggiudicate prima; stessa categoria se >=8) e ingredienti."""
    out = []
    for i in idx:
        H = da < dp[i]
        base = H & (A["crit"] == A["crit"][i]) & (A["proc"] == A["proc"][i])
        m = base & (A["cat"] == A["cat"][i]); stessa = m.sum() >= 8
        if not stessa: m = base
        j = np.nonzero(m)[0]
        if len(j) < 6: continue
        d = V.km(i, j); d = np.where(np.isnan(d), 300.0, d)
        f = dict(i=i, j=j, km=np.log1p(d / 20.0).astype(np.float32), ente=(A["cf"][j] == A["cf"][i]),
                 cat=(A["cat"][j] != A["cat"][i]), tipo=(A["tipo"][j] != A["tipo"][i]),
                 cpv=np.where(A["cpv5"][j] == A["cpv5"][i], 0, np.where(A["cpv3"][j] == A["cpv3"][i], .5, 1)).astype(np.float32),
                 imp=np.abs(limp[j] - limp[i]).astype(np.float32), eta=np.clip((da[i] - da[j]).astype(np.float32) / 365, 0, None),
                 r=rib[j].astype(np.float32), seg=f"{A['crit'][i]}/{A['proc'][i]}", vero=rib[i])
        out.append(f)
    return out
def predici(F, P, K, stat="mediana"):
    pr = np.empty(len(F))
    for n, f in enumerate(F):
        pen = P["km"] * f["km"] - P["ente"] * f["ente"] + P["cat"] * f["cat"] + P["tipo"] * f["tipo"] + P["cpv"] * f["cpv"] + P["imp"] * f["imp"] + P["eta"] * f["eta"]
        k = min(K, len(pen)); s = np.argpartition(pen, k - 1)[:k]; r = f["r"][s]
        pr[n] = np.median(r) if stat == "mediana" else r.mean() if stat == "media" else np.mean(np.sort(r)[k // 5: k - k // 5]) if stat == "tronc" else np.percentile(r, stat)
    return pr
if __name__ == "__main__":
    t0 = time.time()
    tune = df.index[ok & (df.dp >= "2025-01-01").values & (df.dp < "2025-07-01").values].values
    test = df.index[ok & (df.dp >= "2025-07-01").values].values
    FT, FV = prep(tune), prep(test); print("preparate", len(FT), len(FV), f"{time.time()-t0:.0f}s", flush=True)
    P0 = {"km": 1.5, "ente": 1.0, "cat": 3.0, "tipo": 1.41, "cpv": .16, "imp": 2.91, "eta": .4}
    risultati = {}
    for gruppo in ["aperta", "negoziata"]:
        ft = [f for f in FT if f["seg"].endswith(gruppo)]; yt = np.array([f["vero"] for f in ft])
        mae = lambda P, K, st="mediana": np.abs(predici(ft, P, K, st) - yt).mean()
        best, bK, bst = dict(P0), 10, "mediana"; b = mae(best, bK)
        print(gruppo, "partenza", round(b, 3), flush=True)
        for giro in range(2):
            for K in [5, 7, 10, 12, 15, 20]:
                for st in ["mediana", "tronc", "media"]:
                    v = mae(best, K, st)
                    if v < b - 1e-4: b, bK, bst = v, K, st
            for key, mult in itertools.product(list(P0), [0, .5, .75, 1.33, 2]):
                P = dict(best, **{key: best[key] * mult if best[key] else mult})
                v = mae(P, bK, bst)
                if v < b - 1e-4: b, best = v, P
            print(f" giro {giro}: mae {b:.3f} K={bK} {bst} {json.dumps({k: round(x, 2) for k, x in best.items()})}", flush=True)
        risultati[gruppo] = {"P": best, "K": bK, "stat": bst}
    json.dump(risultati, open("tools/test_ribassi/best_v3.json", "w"), indent=1)
    # verdetto sul 2o semestre con bootstrap della differenza contro il metodo in scheda (mediana 10, pesi vecchi)
    rng = np.random.default_rng(0)
    righe = []
    for seg in ["prezzo/aperta", "prezzo/negoziata", "oepv/aperta", "oepv/negoziata"]:
        fv = [f for f in FV if f["seg"] == seg]; y = np.array([f["vero"] for f in fv])
        g = risultati[seg.split("/")[1]]
        e0 = np.abs(predici(fv, P0, 10) - y); e1 = np.abs(predici(fv, g["P"], g["K"], g["stat"]) - y)
        bs = [ (e1[s] - e0[s]).mean() for s in (rng.integers(0, len(y), len(y)) for _ in range(2000))]
        lo, hi = np.percentile(bs, [2.5, 97.5])
        righe.append((seg, len(y), e0.mean(), np.median(e0), e1.mean(), np.median(e1), lo, hi, (e0 <= 3).mean(), (e1 <= 3).mean()))
        print(f"{seg}: gare {len(y)} | in scheda {e0.mean():.2f} (med {np.median(e0):.2f}, ±3 {(e0<=3).mean()*100:.0f}%) | ritarato {e1.mean():.2f} (med {np.median(e1):.2f}, ±3 {(e1<=3).mean()*100:.0f}%) | differenza 95%: {lo:+.2f} .. {hi:+.2f}", flush=True)
    pd.to_pickle(righe, "/tmp/v3_righe.pkl")
