"""Sul server: tutto quello che gli archivi ANAC sanno di una partita IVA (per controllare cosa manca nei profili)."""
import duckdb, glob, sys
CF = sys.argv[1] if len(sys.argv) > 1 else "00651720666"
D = "/opt/garapronta/anac"
con = duckdb.connect()
con.execute("SET memory_limit='1200MB'; SET temp_directory='/opt/garapronta/anac/tmp'")
OPZ = "delim=';', quote='\"', header=true, all_varchar=true, ignore_errors=true"
out = []
def q(t, sql):
    try:
        r = con.execute(sql).fetchall()
        out.append(f"== {t}\n" + "\n".join(" | ".join(str(c) for c in row) for row in r))
    except Exception as ex:
        out.append(f"== {t} ERRORE {ex}")
# attestazione SOA: quali colonne pubblica ANAC e cosa c'è per questa impresa (serve all'iscrizione con la sola partita IVA)
for _f in glob.glob(f"{D}/**/attestato_CKAN.csv", recursive=True)[:1]:
    O2 = "delim=';', header=true, all_varchar=true, ignore_errors=true"
    q("SOA: colonne attestato", f"SELECT column_name FROM (DESCRIBE SELECT * FROM read_csv('{_f}', {O2}))")
    con.execute(f"CREATE TABLE _att AS SELECT * FROM read_csv('{_f}', {O2}) WHERE ATA_impresa_codiceFiscale = '{CF}'")
    for _r in con.execute("SELECT * FROM _att").fetchall():
        out.append("== SOA: riga dell'impresa\n" + "\n".join(f"{c[0]} = {v}" for c, v in zip(con.description, _r)))
    q("SOA: quante attestazioni pubbliche valide hanno ogni colonna piena", f"""SELECT count(*), count(ATA_impresa_denominazione), count(ATA_provincia_nome) FROM read_csv('{_f}', {O2}) WHERE ATA_attestato_stato = 'PUBBLICO'""")
for _f in glob.glob(f"{D}/**/categorie_rilasciate_CKAN.csv", recursive=True)[:1]:
    q("SOA: colonne categorie", f"SELECT column_name FROM (DESCRIBE SELECT * FROM read_csv('{_f}', delim=';', header=true, all_varchar=true, ignore_errors=true))")
agg, aggi, part = f"{D}/csv/aggiudicazioni_csv.csv", f"{D}/csv/aggiudicatari_csv.csv", f"{D}/csv/partecipanti_csv.csv"
cig = ", ".join(f"'{x}'" for x in sorted(glob.glob(f"{D}/csv/cig_csv_*.csv")))
q("colonne aggiudicazioni", f"SELECT column_name FROM (DESCRIBE SELECT * FROM read_csv('{agg}', {OPZ}))")
q("aggiudicazioni vinte per anno (tutti i settori)", f"""
  SELECT substr(a.data_aggiudicazione_definitiva,1,4) anno, count(DISTINCT a.cig), round(sum(TRY_CAST(a.importo_aggiudicazione AS DOUBLE)))
  FROM read_csv('{aggi}', {OPZ}) v JOIN read_csv('{agg}', {OPZ}) a ON a.id_aggiudicazione = v.id_aggiudicazione
  WHERE v.codice_fiscale = '{CF}' GROUP BY 1 ORDER BY 1""")
q("di queste, con CIG nei file CIG che usiamo (2023-2025) e di lavori", f"""
  WITH c AS (SELECT cig, any_value(oggetto_principale_contratto) tipo FROM read_csv([{cig}], {OPZ}, union_by_name=true) GROUP BY 1)
  SELECT substr(a.data_aggiudicazione_definitiva,1,4) anno, coalesce(c.tipo,'CIG NON NEI FILE'), count(DISTINCT a.cig)
  FROM read_csv('{aggi}', {OPZ}) v JOIN read_csv('{agg}', {OPZ}) a ON a.id_aggiudicazione = v.id_aggiudicazione LEFT JOIN c ON c.cig = a.cig
  WHERE v.codice_fiscale = '{CF}' GROUP BY 1, 2 ORDER BY 1, 2""")
q("ultime 15 aggiudicazioni (tutte)", f"""
  SELECT a.data_aggiudicazione_definitiva, a.cig, a.importo_aggiudicazione, a.esito
  FROM read_csv('{aggi}', {OPZ}) v JOIN read_csv('{agg}', {OPZ}) a ON a.id_aggiudicazione = v.id_aggiudicazione
  WHERE v.codice_fiscale = '{CF}' ORDER BY 1 DESC LIMIT 15""")
q("data più recente nel file aggiudicazioni", f"SELECT max(data_aggiudicazione_definitiva) FROM read_csv('{agg}', {OPZ}) WHERE data_aggiudicazione_definitiva <= cast(current_date as varchar)")
q("partecipazioni per anno (dal CIG)", f"""
  SELECT substr(cig,1,1) prima_lettera, count(DISTINCT cig) FROM read_csv('{part}', {OPZ}) WHERE codice_fiscale = '{CF}' GROUP BY 1 ORDER BY 1""")
open(f"/opt/garapronta/diag_impresa.txt", "w").write("\n".join(out))
print("\n".join(out))
