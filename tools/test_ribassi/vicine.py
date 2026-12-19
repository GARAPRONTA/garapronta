"""TEST (19/12/2026): gare gemelle "più vicine e più uguali" (richiesta di Pierfranco).

Differenze rispetto al metodo in produzione (pipeline/ribassi.py):
  - stessa categoria SOA prevalente OBBLIGATORIA (prima pesava solo 0,46: una OS24 poteva entrare tra le gemelle di una OG3);
  - al posto di "stessa provincia / stessa regione / stessa macro-area" la DISTANZA IN KM tra il comune dei lavori e quello
    della gara passata (comune ISTAT dell'esito ANAC; se manca, baricentro della provincia, poi della regione):
    Pescara non vale come Scurcola Marsicana solo perché sono in Abruzzo.
Regola del test (come backtest.py): ogni gara si "prevede" usando solo le gare aggiudicate PRIMA della sua pubblicazione.
Taratura sul primo semestre 2025, verifica sul secondo semestre 2025 (stesse 2.000 gare di finale.py).
Uso (dalla cartella del repository): python3 tools/test_ribassi/vicine.py
"""
import json, sys
import numpy as np
sys.path.insert(0, "tools/test_ribassi")
from backtest import df, A, da, rib, limp, wq, valuta

G = json.load(open("indici/comuni_coord.json"))
CO, PR, RG = G["comuni"], G["province"], G["regioni"]


def _pos(r):
    c = str(r.get("luogo_istat") or "").split(".")[0].strip()
    if c and c != "nan" and c.zfill(6) in CO:
        return CO[c.zfill(6)]
    p = str(r.get("provincia") or "").upper()
    if p in PR:
        return PR[p]
    g = str(r.get("regione") or "").upper().replace("-", " ")
    for k, v in RG.items():
        if k.startswith(g[:8]) and g:
            return v
    return (np.nan, np.nan)


pos = np.array([_pos(r) for r in df[["luogo_istat", "provincia", "regione"]].to_dict("records")], dtype=float)
LAT, LON = np.radians(pos[:, 0]), np.radians(pos[:, 1])
MACRO = df["regione"].fillna("").str.upper().map(
    lambda r: "N" if r in {"PIEMONTE", "VALLE D'AOSTA", "LOMBARDIA", "LIGURIA", "VENETO", "FRIULI VENEZIA GIULIA", "EMILIA ROMAGNA",
                           "PROVINCIA AUTONOMA DI TRENTO", "PROVINCIA AUTONOMA DI BOLZANO"}
    else "C" if r in {"TOSCANA", "UMBRIA", "MARCHE", "LAZIO", "ABRUZZO", "MOLISE", "SARDEGNA"} else "S").values


def km(i, idx):
    dlat, dlon = LAT[idx] - LAT[i], LON[idx] - LON[i]
    a = np.sin(dlat / 2) ** 2 + np.cos(LAT[i]) * np.cos(LAT[idx]) * np.sin(dlon / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


PROD = {"prov": 0.70, "reg": 2.02, "ita": 3.36, "macro": 3.0, "cat": 0.46, "tipo": 1.41, "cpv": 0.16, "imp": 2.91, "eta": 0.40, "k": 60}


def produzione(i, H, P=PROD):
    """Il metodo in produzione oggi (pipeline/ribassi.py), riscritto in numpy."""
    m = H & (A["crit"] == A["crit"][i]) & (A["proc"] == A["proc"][i])
    idx = np.nonzero(m)[0]
    if len(idx) < 6:
        return None
    pen = np.where(A["cf"][idx] == A["cf"][i], 0, np.where(A["provincia"][idx] == A["provincia"][i], P["prov"],
                   np.where(A["regione"][idx] == A["regione"][i], P["reg"],
                            np.where(MACRO[idx] == MACRO[i], P["ita"], P["ita"] + P["macro"])))).astype(float)
    pen += np.where(A["cat"][idx] == A["cat"][i], 0, P["cat"])
    pen += np.where(A["tipo"][idx] == A["tipo"][i], 0, P["tipo"])
    pen += np.where(A["cpv5"][idx] == A["cpv5"][i], 0, np.where(A["cpv3"][idx] == A["cpv3"][i], P["cpv"] / 2, P["cpv"]))
    pen += P["imp"] * np.abs(limp[idx] - limp[i])
    pen += P["eta"] * np.clip((da[i] - da[idx]).astype(float) / 365.0, 0, None)
    k = min(P["k"], len(idx)); sel = np.argpartition(pen, k - 1)[:k]
    w = np.exp(-pen[sel]); r = rib[idx][sel]
    return wq(r, w, .5), wq(r, w, .25), wq(r, w, .75), k


def vicine(i, H, P):
    """Stessa categoria obbligatoria + distanza in km. Se le gemelle della stessa categoria sono meno di P['min'],
    si allarga alle altre categorie con una penalità forte (e la scheda lo dice)."""
    base = H & (A["crit"] == A["crit"][i]) & (A["proc"] == A["proc"][i])
    m = base & (A["cat"] == A["cat"][i])
    stessa = True
    if m.sum() < P["min"]:
        m, stessa = base, False
    idx = np.nonzero(m)[0]
    if len(idx) < 6:
        return None
    d = km(i, idx)
    d = np.where(np.isnan(d), P["km_ignoto"], d)
    pen = P["km"] * np.log1p(d / P["km0"])
    pen -= np.where(A["cf"][idx] == A["cf"][i], P["ente"], 0)      # stesso ente: ancora più vicino
    if not stessa:
        pen += np.where(A["cat"][idx] == A["cat"][i], 0, P["cat_altra"])
    pen += np.where(A["tipo"][idx] == A["tipo"][i], 0, P["tipo"])
    pen += np.where(A["cpv5"][idx] == A["cpv5"][i], 0, np.where(A["cpv3"][idx] == A["cpv3"][i], P["cpv"] / 2, P["cpv"]))
    pen += P["imp"] * np.abs(limp[idx] - limp[i])
    pen += P["eta"] * np.clip((da[i] - da[idx]).astype(float) / 365.0, 0, None)
    k = min(P["k"], len(idx)); sel = np.argpartition(pen, k - 1)[:k]
    w = np.exp(-pen[sel]); r = rib[idx][sel]
    return wq(r, w, .5), wq(r, w, .25), wq(r, w, .75), k


BASE = {"min": 15, "km": 1.0, "km0": 20.0, "km_ignoto": 300.0, "ente": 0.5, "cat_altra": 3.0, "tipo": 1.41, "cpv": 0.16,
        "imp": 2.91, "eta": 0.40, "k": 60}

if __name__ == "__main__" and False:
    rng = np.random.default_rng(1)
    t25 = df.index[(df.dp >= "2025-01-01") & df.crit.isin(["prezzo", "oepv"])].values
    tune = rng.choice(t25[df.dp.values[t25] < np.datetime64("2025-07-01")], 800, replace=False)
    print("taratura (primo semestre 2025, 800 gare)", flush=True)
    print(" produzione", valuta(tune, produzione)[0], flush=True)
    best, bres = dict(BASE), valuta(tune, vicine, P=BASE)[0]
    print(" vicine base", bres, flush=True)
    for chiave, valori in [("km", [0.6, 1.5, 2.2]), ("km0", [8.0, 40.0]), ("k", [30, 90]), ("imp", [2.0, 4.0]),
                           ("tipo", [0.8, 2.0]), ("min", [8, 25]), ("ente", [0.0, 1.0])]:
        for v in valori:
            P = dict(best, **{chiave: v})
            r = valuta(tune, vicine, P=P)[0]
            if r["mae"] < bres["mae"] - 0.005:
                best, bres = P, r
                print(f" meglio con {chiave}={v}: {r}", flush=True)
    json.dump(best, open("tools/test_ribassi/best_vicine.json", "w"), indent=1)
    print("pesi scelti", best, flush=True)
    rng = np.random.default_rng(11)
    t = df.index[(df.dp >= "2025-07-01") & df.crit.isin(["prezzo", "oepv"])].values
    test = rng.choice(t, 2000, replace=False)
    import pandas as pd
    print("\nVERIFICA (secondo semestre 2025, 2.000 gare mai viste nella taratura)", flush=True)
    for nome, fun, kw in [("produzione", produzione, {}), ("vicine", vicine, {"P": best})]:
        r, o = valuta(test, fun, **kw)
        print(f" {nome:10}", r, flush=True)
        d = pd.DataFrame(o, columns=["i", "pred", "vero"]); d["err"] = (d.pred - d.vero).abs()
        d["seg"] = [f"{df.crit[i]}/{df.proc[i]}" for i in d.i]
        print(d.groupby("seg").err.agg(["count", "mean", "median"]).round(2).to_string(), flush=True)
