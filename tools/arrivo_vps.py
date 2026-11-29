"""Lavori in arrivo, parte ANAC (gira sul server italiano dopo la banca dati).
Per ogni CUP: quando è uscito il primo CIG di LAVORI (e se c'è stata prima una gara di progettazione).
Fonti: ANAC open data (CC BY-SA 4.0) dataset 'cup' (CIG-CUP) + CIG mensili 2023-2026 già scaricati dalla banca.
Scrive /opt/garapronta/indici/cupcig.parquet."""
import glob
import os
import time
import urllib.request

import duckdb

D = "/opt/garapronta/anac"
B = "https://dati.anticorruzione.it/opendata/download/dataset"
UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) open data"}
t0 = time.time()

zp = f"{D}/cup_csv.zip"
if not os.path.exists(zp) or time.time() - os.path.getmtime(zp) > 20 * 86400:
    with urllib.request.urlopen(urllib.request.Request(f"{B}/cup/filesystem/cup_csv.zip", headers=UA), timeout=900) as r, \
            open(zp + ".tmp", "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(zp + ".tmp", zp)
os.system(f"cd {D} && unzip -o -q cup_csv.zip -d cup")
cupcsv = glob.glob(f"{D}/cup/*.csv")[0]
print("cup csv", cupcsv, os.path.getsize(cupcsv), flush=True)

cig_csv = sorted(glob.glob(f"{D}/csv/cig_csv_20*.csv"))
print("file CIG", len(cig_csv), flush=True)
OPZ = "delim=';', quote='\"', header=true, all_varchar=true, ignore_errors=true"
con = duckdb.connect()
con.execute("SET memory_limit='1200MB'; SET threads=2; SET temp_directory='/opt/garapronta/anac/tmp'; SET preserve_insertion_order=false")
con.execute(f"CREATE TABLE cc AS SELECT DISTINCT upper(trim(cig)) cig, upper(trim(cup)) cup FROM read_csv('{cupcsv}', {OPZ}) WHERE length(trim(cup)) = 15")
print("coppie cig-cup", con.execute("SELECT count(*), count(DISTINCT cup) FROM cc").fetchone(), flush=True)
con.execute("COPY cc TO '/opt/garapronta/indici/cupcig_coppie.parquet' (FORMAT parquet, COMPRESSION zstd)")
lista = ", ".join(f"'{x}'" for x in cig_csv)
colonne = {d[0] for d in con.execute(f"SELECT * FROM read_csv('{cig_csv[-1]}', {OPZ}) LIMIT 0").description}
print("colonne CIG", sorted(colonne), flush=True)
cpv = "cod_cpv" if "cod_cpv" in colonne else ("cpv" if "cpv" in colonne else "NULL")
con.execute(f"""
CREATE TABLE g AS
SELECT upper(cig) cig, any_value(oggetto_principale_contratto) tipo, any_value(TRY_CAST(data_pubblicazione AS DATE)) data_pub,
       any_value(TRY_CAST(importo_lotto AS DOUBLE)) importo, any_value({cpv}) cpv, any_value(tipo_scelta_contraente) procedura,
       any_value(cf_amministrazione_appaltante) cf_sa
FROM read_csv([{lista}], {OPZ}, union_by_name=true)
WHERE upper(cig) IN (SELECT cig FROM cc)
GROUP BY 1""")
print("cig collegati a un cup", con.execute("SELECT tipo, count(*) FROM g GROUP BY 1").fetchall(), flush=True)
con.execute("""
COPY (
  SELECT cc.cup,
         min(g.data_pub) FILTER (WHERE g.tipo = 'LAVORI') lav_data,
         count(*) FILTER (WHERE g.tipo = 'LAVORI') lav_n,
         sum(g.importo) FILTER (WHERE g.tipo = 'LAVORI') lav_imp,
         arg_min(g.procedura, g.data_pub) FILTER (WHERE g.tipo = 'LAVORI') lav_proc,
         arg_min(g.cig, g.data_pub) FILTER (WHERE g.tipo = 'LAVORI') lav_cig,
         min(g.data_pub) FILTER (WHERE g.tipo = 'SERVIZI' AND g.cpv LIKE '71%') prog_data,
         count(*) FILTER (WHERE g.tipo = 'SERVIZI' AND g.cpv LIKE '71%') prog_n
  FROM cc JOIN g USING (cig) GROUP BY 1
) TO '/opt/garapronta/indici/cupcig.parquet' (FORMAT parquet, COMPRESSION zstd)""")
print("cup con cig:", con.execute("SELECT count(*), count(lav_data), count(prog_data), min(lav_data), max(lav_data) FROM '/opt/garapronta/indici/cupcig.parquet'").fetchone(),
      f"{time.time() - t0:.0f}s", flush=True)
