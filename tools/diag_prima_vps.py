"""Verifica "prima dell'incarico", parte ANAC (gira sul server italiano, sola lettura dei dati già scaricati).
Per ogni CIG di servizi tecnici (CPV 71) 2023-oggi: data, importo, procedura, ente, provincia e gli eventuali CUP collegati.
Scrive /opt/garapronta/indici/prima_tec.parquet e /opt/garapronta/diag_prima_vps.txt. Non modifica nient'altro."""
import glob
import os
import time

import duckdb

D = "/opt/garapronta/anac"
t0 = time.time()
out = open("/opt/garapronta/diag_prima_vps.txt", "w")


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    out.write(s + "\n")
    out.flush()


OPZ = "delim=';', quote='\"', header=true, all_varchar=true, ignore_errors=true"
con = duckdb.connect()
con.execute("SET memory_limit='1200MB'; SET threads=2; SET temp_directory='/opt/garapronta/anac/tmp'; SET preserve_insertion_order=false")
cig_csv = sorted(glob.glob(f"{D}/csv/cig_csv_20*.csv"))
log("file CIG", len(cig_csv), os.path.basename(cig_csv[0]) if cig_csv else "", os.path.basename(cig_csv[-1]) if cig_csv else "")
colonne = {d[0] for d in con.execute(f"SELECT * FROM read_csv('{cig_csv[-1]}', {OPZ}) LIMIT 0").description}
log("colonne", sorted(colonne))


def c(*nomi):
    for n in nomi:
        if n in colonne:
            return n
    return "NULL"


cpv = c("cod_cpv", "cpv")
lista = ", ".join(f"'{x}'" for x in cig_csv)
con.execute(f"""
CREATE TABLE t AS
SELECT upper(trim(cig)) cig, any_value(TRY_CAST(data_pubblicazione AS DATE)) data, any_value(TRY_CAST(importo_lotto AS DOUBLE)) importo,
       any_value({cpv}) cpv, any_value({c('tipo_scelta_contraente')}) proc, any_value({c('cf_amministrazione_appaltante')}) cf,
       any_value({c('denominazione_amministrazione_appaltante')}) ente, any_value({c('provincia')}) prov,
       any_value({c('sezione_regionale')}) sez, any_value(left({c('oggetto_lotto', 'oggetto_gara')}, 160)) ogg,
       any_value({c('ESITO', 'esito')}) esito
FROM read_csv([{lista}], {OPZ}, union_by_name=true)
WHERE oggetto_principale_contratto = 'SERVIZI' AND {cpv} LIKE '71%'
GROUP BY 1""")
log("cig di servizi tecnici", con.execute("SELECT count(*), min(data), max(data) FROM t").fetchone(), f"{time.time() - t0:.0f}s")
log("per anno", con.execute("SELECT year(data), count(*) FROM t GROUP BY 1 ORDER BY 1").fetchall())
cp = "/opt/garapronta/indici/cupcig_coppie.parquet"
if os.path.exists(cp):
    con.execute(f"CREATE TABLE cc AS SELECT * FROM '{cp}'")
else:
    f = glob.glob(f"{D}/cup/*.csv")[0]
    con.execute(f"CREATE TABLE cc AS SELECT DISTINCT upper(trim(cig)) cig, upper(trim(cup)) cup FROM read_csv('{f}', {OPZ}) WHERE length(trim(cup)) = 15")
log("coppie cig-cup", con.execute("SELECT count(*) FROM cc").fetchone())
con.execute("COPY (SELECT t.*, cc.cup FROM t LEFT JOIN cc USING (cig)) TO '/opt/garapronta/indici/prima_tec.parquet' (FORMAT parquet, COMPRESSION zstd)")
log("con cup", con.execute("SELECT count(DISTINCT cig) FROM t JOIN cc USING (cig)").fetchone(), "per anno",
    con.execute("SELECT year(data), count(DISTINCT cig) FROM t JOIN cc USING (cig) GROUP BY 1 ORDER BY 1").fetchall())
log("procedure", con.execute("SELECT proc, count(*) FROM t GROUP BY 1 ORDER BY 2 DESC LIMIT 12").fetchall())
log("fatto", f"{time.time() - t0:.0f}s", os.path.getsize("/opt/garapronta/indici/prima_tec.parquet"))

# ---- Opere finanziate (OpenCUP, open data CC-BY): dai server di GitHub il sito non risponde, dal server italiano sì.
# Teniamo solo: CUP di lavori dal 2022 con costo, regione, province, tipo di ente e data del codice.
import re
import shutil
import urllib.parse
import urllib.request
import zipfile

OC = "/opt/garapronta/indici/opencup_prima.parquet"
UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) open data OpenCUP"}
T = "/opt/garapronta/anac/tmp/oc"
if os.path.exists(OC) and time.time() - os.path.getmtime(OC) < 20 * 86400:
    log("OpenCUP: già sul server", os.path.getsize(OC))
else:
    libero = shutil.disk_usage("/opt/garapronta").free / 1e9
    log(f"disco libero {libero:.1f} GB")
    if libero < 6:
        log("OpenCUP: poco spazio, non scarico")
    else:
        os.makedirs(T, exist_ok=True)
        con.execute("CREATE TABLE oc (cup VARCHAR, costo VARCHAR, regione VARCHAR, prov VARCHAR, tipo_ente VARCHAR, gen VARCHAR, cf VARCHAR, tip VARCHAR, sett VARCHAR, sotto VARCHAR, cop VARCHAR, fin VARCHAR, descr VARCHAR, chiusa VARCHAR)")
        agg = None
        try:
            for ar in ["isole", "nord-est", "nord-ovest", "centro", "sud"]:
                base = f"https://www.opencup.gov.it/portale/web/opencup/dettaglio-opendata-{ar}"
                with urllib.request.urlopen(urllib.request.Request(base, headers=UA), timeout=120) as r:
                    t = r.read().decode("utf-8", "replace")
                m = re.search(r"Dati aggiornati al:?\s*([\d-]{10})", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)))
                agg = agg or (m.group(1) if m else None)
                zu = [l for l in re.findall(r'''href=["\']([^"\']+\.zip[^"\']*)["\']''', t) if "Csv" in l][0]
                zu = urllib.parse.urljoin(base, zu.replace("&amp;", "&"))
                zp = f"{T}/{ar}.zip"
                with urllib.request.urlopen(urllib.request.Request(zu, headers=UA), timeout=1800) as r, open(zp, "wb") as f:
                    shutil.copyfileobj(r, f, 1 << 22)
                z = zipfile.ZipFile(zp)
                for n in sorted(x for x in z.namelist() if x.lower().endswith(".csv")):
                    z.extract(n, T)
                    f = f"{T}/{n}"
                    con.execute(f"""INSERT INTO oc SELECT CUP, COSTO_PROGETTO, REGIONE, SIGLA_PROVINCIA, SOTTOCATEGORIA_SOGGETTO, DATA_GENERAZIONE_CUP,
                                    PIVA_CODFISCALE_SOG_TITOLARE, TIPOLOGIA_INTERVENTO, SETTORE_INTERVENTO, SOTTOSETTORE_INTERVENTO, COPERTURA_FINANZIARIA,
                                    FINANZIAMENTO_PROGETTO, left(DESCRIZIONE_SINTETICA_CUP, 200), DATA_CHIUSURA_REVOCA
                                    FROM read_csv('{f}', delim=';', header=true, all_varchar=true, ignore_errors=true, quote='"', strict_mode=false)
                                    WHERE CODICE_NATURA_INTERVENTO = '03' AND right(DATA_GENERAZIONE_CUP, 4) >= '2022'""")
                    os.remove(f)
                os.remove(zp)
                log("OpenCUP", ar, con.execute("SELECT count(*) FROM oc").fetchone(), f"{time.time() - t0:.0f}s")
                time.sleep(5)
            con.execute(f"""COPY (SELECT cup, max(TRY_CAST(costo AS DOUBLE)) costo, any_value(regione) regione, list(DISTINCT prov) prov,
                            any_value(tipo_ente) tipo_ente, min(TRY_STRPTIME(gen, '%d-%b-%Y'))::DATE gen, any_value(cf) cf, any_value(tip) tip,
                            any_value(sett) sett, any_value(sotto) sotto, any_value(cop) cop, max(TRY_CAST(fin AS DOUBLE)) fin, any_value(descr) descr, any_value(chiusa) chiusa FROM oc GROUP BY 1)
                            TO '{OC}' (FORMAT parquet, COMPRESSION zstd)""")
            log("OpenCUP aggiornato al", agg, "opere", con.execute(f"SELECT count(*), min(gen), max(gen) FROM '{OC}'").fetchone())
        except Exception as ex:
            log("OpenCUP: errore", repr(ex)[:300])
        shutil.rmtree(T, ignore_errors=True)
