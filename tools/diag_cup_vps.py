"""Sul server: fin dove arrivano i CIG mensili e il dataset CIG-CUP? Le colonne dei CIG 2026 hanno il CUP?"""
import glob, duckdb
OPZ = "delim=';', quote='\"', header=true, all_varchar=true, ignore_errors=true"
out = []
con = duckdb.connect()
fs = sorted(glob.glob("/opt/garapronta/anac/csv/cig_csv_20*.csv"))
out.append(f"file CIG: {len(fs)}, ultimi: {[f.split('/')[-1] for f in fs[-4:]]}")
for f in fs[-3:] + fs[:1]:
    cols = [d[0] for d in con.execute(f"SELECT * FROM read_csv('{f}', {OPZ}) LIMIT 0").description]
    n, mx = con.execute(f"SELECT count(*), max(data_pubblicazione) FROM read_csv('{f}', {OPZ})").fetchone()
    out.append(f"{f.split('/')[-1]}: {n} righe, max data {mx}, colonne con cup: {[c for c in cols if 'cup' in c.lower()]}")
cup = glob.glob("/opt/garapronta/anac/cup/*.csv")[0]
lista = ", ".join(f"'{x}'" for x in fs)
out.append("cig del dataset cup per anno di pubblicazione: " + str(con.execute(f"""
  SELECT year(TRY_CAST(g.data_pubblicazione AS DATE)) a, count(*) FROM read_csv('{cup}', {OPZ}) c
  JOIN read_csv([{lista}], {OPZ}, union_by_name=true) g ON upper(g.cig) = upper(c.cig) GROUP BY 1 ORDER BY 1""").fetchall()))
open("/opt/garapronta/diag_cup.txt", "w").write("\n".join(out))
print("\n".join(out))
