"""Verifica "prima dell'incarico": il segnale 'opera finanziata (CUP OpenCUP) senza progettista' c'era PRIMA degli incarichi tecnici dati senza gara?
Legge /tmp/prima_tec.parquet (dal server, dati ANAC) e i CUP di lavori OpenCUP (cache o scaricati). Scrive docs/diag/prima.txt. Solo misura."""
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile

import duckdb

UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) open data OpenCUP"}
AREE = ["isole", "nord-est", "nord-ovest", "centro", "sud"]
W = "/tmp/oc"
os.makedirs(W, exist_ok=True)
os.makedirs("docs/diag", exist_ok=True)
PQ = f"{W}/opencup_lavori.parquet"
t0 = time.time()
F = open("docs/diag/prima.txt", "w")


def log(*a):
    s = " ".join(str(x) for x in a)
    print(f"[{time.time() - t0:5.0f}s]", s, flush=True)
    F.write(s + "\n")
    F.flush()


def get(url, n=4):
    for i in range(n):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as ex:
            print("riprovo", url, ex, flush=True)
            time.sleep(20 * (i + 1))
    raise SystemExit("OpenCUP non risponde")


def scarica(u, p, n=3):
    for i in range(n):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=1800) as r, open(p, "wb") as f:
                while True:
                    b = r.read(1 << 22)
                    if not b:
                        return
                    f.write(b)
        except Exception as ex:
            print("riprovo", u, ex, flush=True)
            time.sleep(30 * (i + 1))
    raise SystemExit("OpenCUP: scarico non riuscito")


con = duckdb.connect(f"{W}/prima.duckdb")
con.execute("SET memory_limit='5GB'; SET threads=4; SET preserve_insertion_order=false")
COLS = """CUP, DESCRIZIONE_SINTETICA_CUP, DESCRIZIONE_INTERVENTO, STRUTTURA_INFRASTRUTTURA, ANNO_DECISIONE, STATO_PROGETTO,
COSTO_PROGETTO, FINANZIAMENTO_PROGETTO, REGIONE, SIGLA_PROVINCIA, PROVINCIA, COMUNE, SOGGETTO_TITOLARE,
PIVA_CODFISCALE_SOG_TITOLARE, SOTTOCATEGORIA_SOGGETTO, TIPOLOGIA_INTERVENTO, SETTORE_INTERVENTO, SOTTOSETTORE_INTERVENTO,
CATEGORIA_INTERVENTO, DATA_GENERAZIONE_CUP, CUP_MASTER, COPERTURA_FINANZIARIA, TIPOLOGIA_CUP, DATA_CHIUSURA_REVOCA"""
if os.path.exists(PQ):
    log("OpenCUP: uso i dati in cache, aggiornati al", open(PQ + ".data").read().strip() if os.path.exists(PQ + ".data") else "?")
else:
    con.execute(f"CREATE OR REPLACE TABLE oc AS SELECT {COLS} FROM (SELECT NULL::VARCHAR {COLS.replace(',', ', NULL::VARCHAR')}) WHERE false")
    agg = None
    for ar in AREE:
        base = f"https://www.opencup.gov.it/portale/web/opencup/dettaglio-opendata-{ar}"
        t = get(base)
        m = re.search(r"Dati aggiornati al:?\s*([\d-]{10})", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)))
        agg = agg or (m.group(1) if m else None)
        zu = [l for l in re.findall(r'''href=["']([^"']+\.zip[^"']*)["']''', t) if "Csv" in l][0]
        zu = urllib.parse.urljoin(base, zu.replace("&amp;", "&"))
        zp = f"{W}/{ar}.zip"
        scarica(zu, zp)
        z = zipfile.ZipFile(zp)
        for n in sorted(x for x in z.namelist() if x.lower().endswith(".csv")):
            z.extract(n, W)
            f = f"{W}/{n}"
            have = {d[0] for d in con.execute(f"SELECT * FROM read_csv('{f}', delim=';', header=true, all_varchar=true, ignore_errors=true, quote='\"', strict_mode=false) LIMIT 0").description}
            sel = ", ".join(c.strip() if c.strip() in have else f"NULL AS {c.strip()}" for c in COLS.split(","))
            con.execute(f"""INSERT INTO oc SELECT {sel} FROM read_csv('{f}', delim=';', header=true, all_varchar=true,
                            ignore_errors=true, quote='"', strict_mode=false)
                            WHERE CODICE_NATURA_INTERVENTO = '03' AND right(DATA_GENERAZIONE_CUP, 4) >= '2022'""")
            os.remove(f)
        os.remove(zp)
        print("fatto", ar, flush=True)
    con.execute(f"COPY oc TO '{PQ}' (FORMAT parquet, COMPRESSION zstd)")
    open(PQ + ".data", "w").write(str(agg))
    log("OpenCUP scaricato, aggiornato al", agg)
con.execute(f"""
CREATE OR REPLACE TABLE cup AS
SELECT CUP cup, max(TRY_CAST(COSTO_PROGETTO AS DOUBLE)) costo, any_value(REGIONE) regione, list(DISTINCT SIGLA_PROVINCIA) prov,
       any_value(SOTTOCATEGORIA_SOGGETTO) tipo_ente, any_value(TIPOLOGIA_INTERVENTO) tip,
       min(TRY_STRPTIME(DATA_GENERAZIONE_CUP, '%d-%b-%Y'))::DATE gen
FROM '{PQ}' GROUP BY CUP""")
log("opere (CUP di lavori dal 2022):", con.execute("SELECT count(*), min(gen), max(gen) FROM cup").fetchone())
con.execute("CREATE OR REPLACE TABLE tec AS SELECT * FROM '/tmp/prima_tec.parquet' WHERE data IS NOT NULL")
FINE = con.execute("SELECT max(data) FROM tec WHERE data <= current_date").fetchone()[0]
log("incarichi tecnici ANAC (CPV 71) fino al", FINE, "righe", con.execute("SELECT count(DISTINCT cig) FROM tec").fetchone()[0])
log("con CUP per anno (cig totali, cig con cup):", con.execute("SELECT year(data), count(DISTINCT cig), count(DISTINCT cig) FILTER (WHERE cup IS NOT NULL) FROM tec GROUP BY 1 ORDER BY 1").fetchall())
# ultimo mese in cui il collegamento CIG-CUP è ancora pieno
FC = con.execute("SELECT max(data) FROM tec WHERE cup IS NOT NULL AND data <= current_date").fetchone()[0]
log("ultimo incarico con CUP collegato:", FC)

# primo incarico tecnico per ogni opera
con.execute("CREATE OR REPLACE TABLE primo AS SELECT cup, min(data) d1, count(DISTINCT cig) n FROM tec WHERE cup IS NOT NULL GROUP BY 1")
# una riga per incarico: l'opera collegata più vecchia presente in OpenCUP
con.execute("""
CREATE OR REPLACE TABLE inc AS
SELECT t.cig, any_value(t.data) data, any_value(t.importo) importo, any_value(t.proc) proc, any_value(t.prov) prov_cig, any_value(t.sez) sez,
       count(t.cup) n_cup, count(c.cup) n_oc, min(c.gen) gen, max(c.costo) costo, flatten(list(c.prov)) prov_oc, any_value(c.regione) regione,
       bool_or(p.d1 = t.data) primo
FROM tec t LEFT JOIN cup c USING (cup) LEFT JOIN primo p USING (cup) GROUP BY 1""")
DIR = "proc ILIKE '%AFFIDAMENTO DIRETTO%'"
ZONE = {"ITALIA": "true", "ABRUZZO": "(regione ILIKE 'ABRUZZO' OR sez ILIKE '%ABRUZZO%' OR prov_cig ILIKE ANY ('%AQUILA%','CHIETI','PESCARA','TERAMO'))",
        "L'AQUILA": "(list_contains(prov_oc, 'AQ') OR prov_cig ILIKE '%AQUILA%')"}
log("valori provincia nei CIG (esempi):", con.execute("SELECT prov_cig, count(*) FROM inc GROUP BY 1 ORDER BY 2 DESC LIMIT 6").fetchall())


def q(sql):
    return con.execute(sql).fetchone()


def pc(a, b):
    return f"{100 * a / b:.0f}%" if b else "-"


for per, d0, d1 in (("2025 intero", "2025-01-01", "2025-12-31"), ("2024 intero", "2024-01-01", "2024-12-31")):
    for zona, wz in ZONE.items():
        base = f"data BETWEEN DATE '{d0}' AND DATE '{d1}' AND {DIR} AND importo < 140000 AND {wz}"
        n, ncup, noc, n150 = q(f"SELECT count(*), count(*) FILTER (WHERE n_cup > 0), count(*) FILTER (WHERE n_oc > 0), count(*) FILTER (WHERE n_oc > 0 AND costo >= 150000) FROM inc WHERE {base}")
        log(f"\n=== {per} · {zona} · incarichi tecnici dati senza gara sotto 140 mila: {n}")
        log(f"  A. con un codice opera (CUP): {ncup} ({pc(ncup, n)}) · opera di lavori presente in OpenCUP: {noc} ({pc(noc, n)}) · opera da 150 mila in su: {n150} ({pc(n150, n)})")
        for nome, extra in (("tutti gli incarichi legati a un'opera", "true"), ("solo il PRIMO incarico tecnico dell'opera", "primo"),
                            ("solo il primo, opere da 150 mila in su", "primo AND costo >= 150000")):
            w = f"{base} AND n_oc > 0 AND gen >= DATE '2023-01-01' AND {extra}"
            r = q(f"""SELECT count(*), count(*) FILTER (WHERE data < gen), count(*) FILTER (WHERE data - gen BETWEEN 0 AND 29),
                      count(*) FILTER (WHERE data - gen BETWEEN 30 AND 59), count(*) FILTER (WHERE data - gen BETWEEN 60 AND 179),
                      count(*) FILTER (WHERE data - gen BETWEEN 180 AND 364), count(*) FILTER (WHERE data - gen >= 365),
                      median(data - gen), count(*) FILTER (WHERE data - gen >= 60) FROM inc WHERE {w}""")
            m = r[0]
            log(f"  B. {nome}: {m} · incarico PRIMA del codice {r[1]} ({pc(r[1], m)}) · entro 30 gg {r[2]} ({pc(r[2], m)}) · 30-59 gg {r[3]} ({pc(r[3], m)}) · "
                f"60-179 gg {r[4]} ({pc(r[4], m)}) · 180-364 gg {r[5]} ({pc(r[5], m)}) · oltre un anno {r[6]} ({pc(r[6], m)}) · mediana {r[7]} gg")
            log(f"     segnale visibile almeno 60 giorni prima: {r[8]} su {m} legati a un'opera = {pc(r[8], n)} di TUTTI gli incarichi della zona")
        log("  per fascia di importo (quota con opera in OpenCUP):", con.execute(f"""SELECT CASE WHEN importo < 5000 THEN '1) <5k' WHEN importo < 20000 THEN '2) 5-20k' WHEN importo < 40000 THEN '3) 20-40k' ELSE '4) 40-140k' END f,
            count(*), round(100.0 * count(*) FILTER (WHERE n_oc > 0) / count(*)), round(100.0 * count(*) FILTER (WHERE n_oc > 0 AND data - gen >= 60) / count(*)) FROM inc WHERE {base} GROUP BY 1 ORDER BY 1""").fetchall())

# C. Quante opere "finanziate senza progettista" ricevono davvero un incarico tecnico, e quando
log("\n=== C. Opere finanziate da 150 mila a 20 milioni: quante ricevono un incarico tecnico registrato su ANAC")
for zona, wz in (("ITALIA", "true"), ("ABRUZZO", "regione ILIKE 'ABRUZZO'"), ("L'AQUILA", "list_contains(prov, 'AQ')")):
    for anno in (2023, 2024):
        oss = f"DATE '{FC}'"
        r = q(f"""SELECT count(*), count(*) FILTER (WHERE p.d1 < c.gen), count(*) FILTER (WHERE p.d1 >= c.gen AND p.d1 < c.gen + 60),
                  count(*) FILTER (WHERE p.d1 >= c.gen + 60 AND p.d1 < c.gen + 365), count(*) FILTER (WHERE p.d1 >= c.gen + 365),
                  count(*) FILTER (WHERE p.d1 IS NULL)
                  FROM cup c LEFT JOIN primo p USING (cup)
                  WHERE c.costo BETWEEN 150000 AND 20000000 AND year(c.gen) = {anno} AND c.gen + 365 <= {oss} AND {wz}""")
        n = r[0]
        ancora = n - r[1] - r[2]          # opere ancora "senza progettista" 60 giorni dopo il codice: è quando noi potremmo segnalarle
        log(f"  {zona} · opere con codice del {anno}: {n} · incarico già prima del codice {r[1]} ({pc(r[1], n)}) · nei primi 60 gg {r[2]} ({pc(r[2], n)}) · "
            f"tra 60 gg e 1 anno {r[3]} ({pc(r[3], n)}) · dopo 1 anno {r[4]} ({pc(r[4], n)}) · nessun incarico registrato {r[5]} ({pc(r[5], n)})")
        log(f"     di quelle che avremmo segnalato (senza incarico dopo 60 gg: {ancora}), hanno avuto un incarico entro l'anno: {r[3]} = {pc(r[3], ancora)}")
log("\nprocedure degli incarichi sotto 140 mila nel 2025:", con.execute("SELECT proc, count(*) FROM inc WHERE year(data) = 2025 AND importo < 140000 GROUP BY 1 ORDER BY 2 DESC LIMIT 8").fetchall())
log("fine")
