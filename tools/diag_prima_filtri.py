"""Quali opere finanziate diventano davvero un incarico tecnico? Misura onesta: si guarda l'elenco com'era in una data e si conta cosa è successo DOPO.
Si impara sul 1/1/2024 (esito nel 2024) e si controlla sul 1/1/2025 (esito nel 2025, mai visto). Scrive docs/diag/prima_filtri.txt. Solo misura."""
import os

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

os.makedirs("docs/diag", exist_ok=True)
F = open("docs/diag/prima_filtri.txt", "w")


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    F.write(s + "\n")
    F.flush()


con = duckdb.connect()
con.execute("CREATE TABLE cup AS SELECT * FROM '/tmp/opencup_prima.parquet' WHERE gen IS NOT NULL")
con.execute("CREATE TABLE tec AS SELECT * FROM '/tmp/prima_tec.parquet' WHERE data IS NOT NULL")
con.execute("CREATE TABLE lav AS SELECT cup, lav_data FROM '/tmp/cupcig.parquet'")
con.execute("CREATE TABLE primo AS SELECT cup, min(data) d1, arg_min(importo, data) imp1, arg_min(proc, data) proc1 FROM tec WHERE cup IS NOT NULL GROUP BY 1")
con.execute("CREATE TABLE inc AS SELECT cig, any_value(data) data, any_value(cf) cf, any_value(importo) importo, count(cup) n_cup FROM tec WHERE proc ILIKE '%AFFIDAMENTO DIRETTO%' AND importo < 140000 GROUP BY 1")
ESC = "sfalci|verde|pulizia|sgombero neve|segnaletica|asfaltatur|bitumatur"


def foto(t):
    """Elenco delle opere com'era il giorno t: nessun incarico tecnico e nessuna gara di lavori fino a quel giorno. Tutto ciò che descrive l'ente è PRIMA di t."""
    return con.execute(f"""
    WITH e AS (SELECT cf, count(*) FILTER (WHERE data >= DATE '{t}' - INTERVAL 12 MONTH) inc12, count(*) FILTER (WHERE data >= DATE '{t}' - INTERVAL 3 MONTH) inc3,
                      count(*) FILTER (WHERE data >= DATE '{t}' - INTERVAL 12 MONTH AND n_cup > 0) inccup12, max(data) ult FROM inc WHERE data < DATE '{t}' GROUP BY 1),
         s AS (SELECT c.cf, count(*) op, count(*) FILTER (WHERE p.d1 < DATE '{t}') op_inc, count(*) FILTER (WHERE l.lav_data < DATE '{t}') op_lav
               FROM cup c LEFT JOIN primo p USING (cup) LEFT JOIN lav l USING (cup) WHERE c.gen < DATE '{t}' AND c.costo >= 150000 GROUP BY 1)
    SELECT c.cup, c.costo, c.fin, c.regione, list_contains(c.prov, 'AQ') aq, c.tipo_ente, c.tip, c.sett, c.sotto, c.cop, c.descr, c.cf,
           date_diff('day', c.gen, DATE '{t}') eta, coalesce(e.inc12, 0) inc12, coalesce(e.inc3, 0) inc3, coalesce(e.inccup12, 0) inccup12,
           coalesce(date_diff('day', e.ult, DATE '{t}'), 9999) ult, s.op, s.op_inc / s.op qinc, s.op_lav / s.op qlav,
           coalesce(p.d1 < DATE '{t}' + INTERVAL 6 MONTH, false) y6, coalesce(p.d1 < DATE '{t}' + INTERVAL 12 MONTH, false) y12,
           coalesce(l.lav_data < DATE '{t}' + INTERVAL 12 MONTH, false) lav12, p.imp1, p.proc1
    FROM cup c LEFT JOIN primo p USING (cup) LEFT JOIN lav l USING (cup) LEFT JOIN e ON e.cf = c.cf LEFT JOIN s ON s.cf = c.cf
    WHERE c.gen < DATE '{t}' AND c.gen >= DATE '{t}' - INTERVAL 24 MONTH AND c.costo BETWEEN 150000 AND 20000000
      AND (p.d1 IS NULL OR p.d1 >= DATE '{t}') AND (l.lav_data IS NULL OR l.lav_data >= DATE '{t}')
      AND coalesce(c.tip, '') <> 'MANUTENZIONE ORDINARIA' AND NOT regexp_matches(lower(coalesce(c.descr, '')), '{ESC}')""").df()


A, B = foto("2024-01-01"), foto("2025-01-01")
pc = lambda d, y="y12": f"{100 * d[y].mean():.0f}%" if len(d) else "-"
for n, d in (("1/1/2024", A), ("1/1/2025", B)):
    log(f"elenco al {n}: opere {len(d)} · incarico entro 6 mesi {pc(d, 'y6')} · entro 12 mesi {pc(d)} · gara di lavori entro 12 mesi senza incarico visto {100 * (d.lav12 & ~d.y12).mean():.0f}%")
log("\n--- un filtro alla volta, elenco al 1/1/2025 (numero opere, incarico entro 12 mesi)")


def fasce(nome, col, tagli):
    x = pd.cut(B[col], tagli)
    log(nome, " · ".join(f"{k}: {len(g)} → {pc(g)}" for k, g in B.groupby(x, observed=True)))


fasce("età in giorni:", "eta", [-1, 30, 60, 120, 180, 365, 800])
fasce("costo:", "costo", [1e5, 3e5, 6e5, 1e6, 2e6, 5.4e6, 2e7])
fasce("incarichi dell'ente negli ultimi 12 mesi:", "inc12", [-1, 0, 2, 5, 10, 20, 50, 1e6])
fasce("quota di opere dell'ente che hanno avuto un incarico:", "qinc", [-.01, 0, .1, .2, .3, .5, 1])
for c in ("tipo_ente", "tip", "sett", "cop"):
    log(c + ":", " · ".join(f"{k}: {len(g)} → {pc(g)}" for k, g in sorted(B.groupby(c), key=lambda z: -len(z[1]))[:10]))

NUM = ["costo", "fin", "eta", "inc12", "inc3", "inccup12", "ult", "op", "qinc", "qlav"]
CAT = ["regione", "tipo_ente", "tip", "sett", "sotto", "cop"]
PAR = ["progettazion", "scuol", "strad", "sism", "dissest", "frana", "efficientamento", "palestr", "ciclab", "fogn", "idric", "restaur", "riqualificazion", "manutenzion", "ampliament", "pnrr", "messa in sicurezza", "illuminazion", "cimiter"]


def X(d, liv):
    x = d[NUM].astype(float).copy()
    x["fq"] = x.fin / x.costo
    for c in CAT:
        x[c] = d[c].map({k: i for i, k in enumerate(liv[c])}).fillna(-1)
    t = d.descr.fillna("").str.lower()
    for p in PAR:
        x["p_" + p] = t.str.contains(p, regex=False).astype(int)
    return x


liv = {c: list(A[c].value_counts().index[:200]) for c in CAT}
XA, XB = X(A, liv), X(B, liv)
for y, nome in (("y6", "6 mesi"), ("y12", "12 mesi")):
    m = HistGradientBoostingClassifier(max_iter=250, learning_rate=.05, max_leaf_nodes=24, min_samples_leaf=60, l2_regularization=2, random_state=1).fit(XA, A[y])
    B["p"] = m.predict_proba(XB)[:, 1]
    log(f"\n=== Punteggio imparato sul 2024 e provato sul 2025 · incarico entro {nome} · capacità di ordinare (AUC) {roc_auc_score(B[y], B.p):.3f}")
    for zona, d in (("ITALIA", B), ("ABRUZZO", B[B.regione.fillna("").str.upper() == "ABRUZZO"]), ("L'AQUILA", B[B.aq.fillna(False).astype(bool)])):
        d = d.sort_values("p", ascending=False)
        r = []
        for q in (.02, .05, .1, .2, .3, 1):
            k = max(1, int(len(d) * q)); h = d.head(k)
            r.append(f"prime {100 * q:.0f}% ({k}): {pc(h, y)} a segno, prende {100 * h[y].sum() / max(1, d[y].sum()):.0f}% degli incarichi")
        log(f"  {zona} opere {len(d)}, incarichi {int(d[y].sum())}: " + " | ".join(r))
        r = []
        for k in (10, 20, 30, 50):
            h = d.head(k); r.append(f"prime {k}: {int(h[y].sum())}")
        log("     conteggio:", " · ".join(r), "· massimo 3 per ente:", " · ".join(f"prime {k}: {int(d.groupby('cf').head(3).head(k)[y].sum())}" for k in (10, 20, 30)))
# enti: chi darà altri incarichi nei 90 giorni dopo
log("\n=== ENTI: incarichi tecnici sotto 140 mila nei 12 mesi prima del 1/10/2025 → almeno uno nei 90 giorni dopo")
E = con.execute("""SELECT cf, any_value(z) z, count(*) FILTER (WHERE data < DATE '2025-10-01') prima, count(*) FILTER (WHERE data >= DATE '2025-10-01') dopo
  FROM (SELECT i.*, CASE WHEN t.prov ILIKE '%AQUILA%' THEN 'AQ' WHEN t.sez ILIKE '%ABRUZZO%' OR t.prov IN ('CHIETI','PESCARA','TERAMO') THEN 'ABR' ELSE '' END z
        FROM inc i JOIN (SELECT cig, any_value(prov) prov, any_value(sez) sez FROM tec GROUP BY 1) t USING (cig)) WHERE data >= DATE '2024-10-01' GROUP BY 1""").df()
for zona, d in (("ITALIA", E), ("ABRUZZO", E[E.z != ""]), ("L'AQUILA", E[E.z == "AQ"])):
    tot = d.dopo.sum()
    log(f"  {zona}:", " | ".join(f"{a}-{b if b < 1e6 else 'oltre'} incarichi: {len(h)} enti, {100 * (h.dopo > 0).mean():.0f}% ne dà altri, {100 * h.dopo.sum() / max(1, tot):.0f}% degli incarichi"
        for a, b in ((0, 0), (1, 2), (3, 5), (6, 12), (13, 30), (31, 10**9)) for h in [d[(d.prima >= a) & (d.prima <= b)]] if len(h)))
log("fine")
