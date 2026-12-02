"""Esporta dal database ANAC del server italiano tutte le gare di LAVORI aggiudicate con ribasso, con i dati che servono
al motore "quanto si ribassa per vincere" (test sullo storico e gare gemelle).
Gira sul server dopo banca_vps.py (usa le tabelle già costruite e i CSV dei CIG già scaricati).
Uscita: /opt/garapronta/indici/esiti_lavori.csv.gz
"""
import glob
import duckdb

D = "/opt/garapronta/anac"
OUT = "/opt/garapronta/indici/esiti_lavori.csv.gz"
OPZ = "delim=';', quote='\"', header=true, all_varchar=true, ignore_errors=true"

con = duckdb.connect(f"{D}/banca.duckdb")
con.execute("SET memory_limit='1200MB'; SET threads=2; SET temp_directory='/opt/garapronta/anac/tmp'; SET preserve_insertion_order=false")
cig_csv = sorted(glob.glob(f"{D}/csv/cig_csv_*.csv"))
print("file CIG:", len(cig_csv), flush=True)
lista = ", ".join(f"'{x}'" for x in cig_csv)
colonne = {c[0].lower() for c in con.execute(f"DESCRIBE SELECT * FROM read_csv('{cig_csv[-1]}', {OPZ}) LIMIT 0").fetchall()}
print("colonne:", sorted(colonne), flush=True)
VOGLIO = ["cod_cpv", "descrizione_cpv", "importo_complessivo_gara", "n_lotti_componenti", "settore", "flag_pnrr_pnc",
          "sezione_regionale", "codice_ausa", "cod_tipo_scelta_contraente", "durata_prevista", "cod_modalita_realizzazione",
          "esito", "data_scadenza_offerta", "flag_prevalente", "importo_sicurezza", "luogo_istat", "codice_nuts"]
sel = ", ".join(f"any_value({c}) AS {c}" for c in VOGLIO if c in colonne)
con.execute(f"""CREATE OR REPLACE TEMP TABLE extra AS
SELECT cig, {sel} FROM read_csv([{lista}], {OPZ}, union_by_name=true)
WHERE oggetto_principale_contratto = 'LAVORI' GROUP BY cig""")
con.execute(f"""COPY (
  SELECT e.*, l.data_pub, l.aq, l.modalita, x.* EXCLUDE (cig)
  FROM esiti e JOIN lavori l USING (cig) LEFT JOIN extra x USING (cig)
) TO '{OUT}' (HEADER, DELIMITER ';', COMPRESSION gzip)""")
print("righe:", con.execute(f"SELECT count(*) FROM read_csv('{OUT}', delim=';', header=true)").fetchone(), flush=True)
