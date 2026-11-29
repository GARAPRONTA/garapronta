"""Lavori in arrivo: banca dei lavori pubblici finanziati (OpenCUP, CC-BY) che non hanno ancora una gara (ANAC, CC BY-SA 4.0),
con la probabilità che la gara esca nei prossimi 12 mesi MISURATA sullo storico 2023-2026.

Gira su GitHub Actions (disco e banda). Richiede /tmp/cupcig.parquet prodotto da tools/arrivo_vps.py sul server italiano.
Scrive:
  indici/arrivo/<regione>.json.gz   elenco per regione (lavori senza gara, dal più grande)
  indici/arrivo_storico.json        quanto e quando i CUP di lavori diventano gara (per costo, ente, tipologia, età)
  indici/arrivo_visti.json.gz       CUP -> primo mese in cui GaraPronta li ha segnalati (per "Te l'avevamo detto")
"""
import gzip
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import date

import duckdb

UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) open data OpenCUP"}
AREE = ["isole", "nord-est", "nord-ovest", "centro", "sud"]
W = "/tmp/oc"
os.makedirs(W, exist_ok=True)
os.makedirs("indici/arrivo", exist_ok=True)
OGGI = date.today()
t0 = time.time()


def log(*a):
    print(f"[{time.time() - t0:5.0f}s]", *a, flush=True)


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read().decode("utf-8", "replace")


def scarica(u, p):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=1800) as r, open(p, "wb") as f:
        while True:
            b = r.read(1 << 22)
            if not b:
                break
            f.write(b)


con = duckdb.connect(f"{W}/arrivo.duckdb")
con.execute("SET memory_limit='5GB'; SET threads=4; SET preserve_insertion_order=false")
COLS = """CUP, DESCRIZIONE_SINTETICA_CUP, DESCRIZIONE_INTERVENTO, STRUTTURA_INFRASTRUTTURA, ANNO_DECISIONE, STATO_PROGETTO,
COSTO_PROGETTO, FINANZIAMENTO_PROGETTO, REGIONE, SIGLA_PROVINCIA, PROVINCIA, COMUNE, SOGGETTO_TITOLARE,
PIVA_CODFISCALE_SOG_TITOLARE, SOTTOCATEGORIA_SOGGETTO, TIPOLOGIA_INTERVENTO, SETTORE_INTERVENTO, SOTTOSETTORE_INTERVENTO,
CATEGORIA_INTERVENTO, DATA_GENERAZIONE_CUP, CUP_MASTER, COPERTURA_FINANZIARIA, TIPOLOGIA_CUP, DATA_CHIUSURA_REVOCA"""
PQ = f"{W}/opencup_lavori.parquet"     # in cache tra un'esecuzione e l'altra (stesso aggiornamento OpenCUP)
aggiornato = None
pagine = {}
for ar in ([] if os.environ.get("OFFLINE") else AREE):
    pag = f"https://www.opencup.gov.it/portale/web/opencup/dettaglio-opendata-{ar}"
    t = get(pag)
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", t, flags=re.S)))
    m = re.search(r"Dati aggiornati al:?\s*([\d-]{10})", txt)
    aggiornato = aggiornato or (m.group(1) if m else None)
    pagine[ar] = t
if os.environ.get("OFFLINE"):
    aggiornato = open(PQ + ".data").read().strip()
log("OpenCUP aggiornato al", aggiornato)
if os.path.exists(PQ) and open(PQ + ".data").read().strip() == str(aggiornato):
    log("uso i dati OpenCUP già filtrati in cache")
else:
    con.execute(f"CREATE OR REPLACE TABLE oc AS SELECT {COLS} FROM (SELECT NULL::VARCHAR {COLS.replace(',', ', NULL::VARCHAR')}) WHERE false")
    for ar in AREE:
        t = pagine[ar]
        zu = [l for l in re.findall(r'''href=["']([^"']+\.zip[^"']*)["']''', t) if "Csv" in l][0]
        zu = urllib.parse.urljoin(f"https://www.opencup.gov.it/portale/web/opencup/dettaglio-opendata-{ar}", zu.replace("&amp;", "&"))
        zp = f"{W}/{ar}.zip"
        log("scarico", ar, zu)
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
            log("  ", n, con.execute("SELECT count(*) FROM oc").fetchone())
        os.remove(zp)
    con.execute(f"COPY oc TO '{PQ}' (FORMAT parquet, COMPRESSION zstd)")
    open(PQ + ".data", "w").write(str(aggiornato))
    log("parquet", os.path.getsize(PQ))
con.execute(f"CREATE OR REPLACE VIEW ocv AS SELECT * FROM '{PQ}'")

# una riga per CUP (i file per area ripetono il CUP per ogni comune)
con.execute("""
CREATE OR REPLACE TABLE cup AS
SELECT CUP cup,
       any_value(DESCRIZIONE_SINTETICA_CUP) descr_sint, any_value(DESCRIZIONE_INTERVENTO) descr, any_value(STRUTTURA_INFRASTRUTTURA) struttura,
       any_value(STATO_PROGETTO) stato, max(TRY_CAST(COSTO_PROGETTO AS DOUBLE)) costo, max(TRY_CAST(FINANZIAMENTO_PROGETTO AS DOUBLE)) fin,
       any_value(REGIONE) regione, list(DISTINCT SIGLA_PROVINCIA) prov, list(DISTINCT COMUNE) comuni,
       any_value(SOGGETTO_TITOLARE) ente, any_value(PIVA_CODFISCALE_SOG_TITOLARE) cf_ente, any_value(SOTTOCATEGORIA_SOGGETTO) tipo_ente,
       any_value(TIPOLOGIA_INTERVENTO) tipologia, any_value(SETTORE_INTERVENTO) settore, any_value(SOTTOSETTORE_INTERVENTO) sottosettore,
       any_value(CATEGORIA_INTERVENTO) categoria, any_value(COPERTURA_FINANZIARIA) copertura, any_value(CUP_MASTER) master,
       min(TRY_STRPTIME(DATA_GENERAZIONE_CUP, '%d-%b-%Y'))::DATE gen, count(DISTINCT REGIONE) n_reg
FROM ocv GROUP BY CUP""")
log("cup lavori dal 2022:", con.execute("SELECT count(*), min(gen), max(gen) FROM cup").fetchone())
con.execute("CREATE OR REPLACE TABLE cc AS SELECT * FROM '/tmp/cupcig.parquet'")
fine_cig = con.execute("SELECT max(lav_data) FROM cc").fetchone()[0]
log("CIG fino al", fine_cig)
con.execute("""
CREATE OR REPLACE TABLE u AS
SELECT c.*, cc.lav_data, cc.lav_n, cc.lav_imp, cc.lav_proc, cc.lav_cig, cc.prog_data, cc.prog_n,
       CASE WHEN costo < 150000 THEN 'A' WHEN costo < 1000000 THEN 'B' WHEN costo < 5404000 THEN 'C' ELSE 'D' END fascia,
       CASE WHEN tipo_ente ILIKE '%COMUNAL%' THEN 'comune' WHEN tipo_ente ILIKE '%PROVINC%' OR tipo_ente ILIKE '%METROPOLIT%' THEN 'provincia'
            WHEN tipo_ente ILIKE '%REGIONAL%' THEN 'regione' ELSE 'altro' END tente
FROM cup c LEFT JOIN cc USING (cup)""")

# ---------------------------------------------------------------- storico: quanti CUP diventano gara e dopo quanto
FINE = fine_cig
oss = f"DATE '{FINE}'"


def tasso(where, mesi):
    """Quota di CUP (generati in un periodo osservabile per intero) con un CIG di lavori entro `mesi` dalla generazione."""
    return con.execute(f"""
        SELECT count(*), count(*) FILTER (WHERE lav_data IS NOT NULL AND lav_data <= gen + INTERVAL {mesi} MONTH)
        FROM u WHERE costo >= 150000 AND gen >= DATE '2023-01-01' AND gen + INTERVAL {mesi} MONTH <= {oss} AND {where}""").fetchone()


storico = {"fonte": "OpenCUP (CC-BY) + ANAC CIG-CUP e CIG 2023-2026 (CC BY-SA 4.0)", "opencup_al": aggiornato,
           "cig_fino_al": str(FINE), "generato": str(OGGI), "gruppi": {}}
gruppi = {"tutti": "true"}
for f_, d in (("B", "150 mila-1 milione"), ("C", "1-5,4 milioni"), ("D", "sopra la soglia UE (5,4 milioni)")):
    gruppi[f"fascia {d}"] = f"fascia = '{f_}'"
for t_ in ("comune", "provincia", "regione", "altro"):
    gruppi[f"ente {t_}"] = f"tente = '{t_}'"
gruppi["con progettazione già affidata"] = "prog_data IS NOT NULL AND prog_data <= gen + INTERVAL 6 MONTH"
for nome, w in gruppi.items():
    r6, r12, r18, r24 = (tasso(w, m) for m in (6, 12, 18, 24))
    attesa = con.execute(f"""SELECT median(date_diff('day', gen, greatest(lav_data, gen))) FROM u
                             WHERE costo >= 150000 AND gen >= DATE '2023-01-01' AND lav_data IS NOT NULL AND {w}""").fetchone()[0]
    storico["gruppi"][nome] = {"n": r12[0], "entro6": round(r6[1] / r6[0] * 100) if r6[0] else None,
                               "entro12": round(r12[1] / r12[0] * 100) if r12[0] else None,
                               "entro18": round(r18[1] / r18[0] * 100) if r18[0] else None,
                               "entro24": round(r24[1] / r24[0] * 100) if r24[0] else None,
                               "attesa_mesi": round(attesa / 30.4) if attesa is not None else None}
    log("storico", nome, storico["gruppi"][nome])

# probabilità condizionata all'età: tra i CUP ancora senza gara a età a (mesi), quanti la fanno nei 12 mesi dopo
haz = {}
for fascia in ("B", "C", "D", "*"):
    for a in (0, 6, 12, 18, 24, 30):
        wf = "true" if fascia == "*" else f"fascia = '{fascia}'"
        n, k = con.execute(f"""
            SELECT count(*), count(*) FILTER (WHERE lav_data > gen + INTERVAL {a} MONTH AND lav_data <= gen + INTERVAL {a + 12} MONTH)
            FROM u WHERE costo >= 150000 AND gen >= DATE '2023-01-01' AND {wf}
              AND gen + INTERVAL {a + 12} MONTH <= {oss}
              AND (lav_data IS NULL OR lav_data > gen + INTERVAL {a} MONTH)""").fetchone()
        haz[f"{fascia}|{a}"] = {"n": n, "p": round(k / n * 100) if n >= 80 else None}
storico["prob12_per_eta"] = haz
log("probabilità per età", haz)
esempio = con.execute("SELECT cup FROM u WHERE stato = 'ATTIVO' AND costo > 1000000 LIMIT 1").fetchone()[0]
storico["url_progetto"] = None
modelli = () if os.environ.get("OFFLINE") else ("https://www.opencup.gov.it/portale/progetto/-/cup/{cup}", "https://opencup.gov.it/portale/progetto/-/cup/{cup}",
                "https://www.opencup.gov.it/portale/web/opencup/home/progetto/-/cup/{cup}")
for modello in modelli:
    try:
        if esempio in get(modello.format(cup=esempio)):
            storico["url_progetto"] = modello
            break
    except Exception as ex:
        log("url progetto no", modello, ex)
log("url scheda progetto:", storico["url_progetto"])
json.dump(storico, open("indici/arrivo_storico.json", "w"), ensure_ascii=False, indent=1)


def prob(fascia, eta_mesi):
    a = max(x for x in (0, 6, 12, 18, 24, 30) if x <= max(0, eta_mesi))
    for k in (f"{fascia}|{a}", f"*|{a}"):
        if haz.get(k, {}).get("p") is not None:
            return haz[k]["p"]
    return None


# ---------------------------------------------------------------- categoria SOA probabile (dalla classificazione CUP)
def cat_probabile(r):
    s = " ".join(str(r.get(k) or "") for k in ("sottosettore", "categoria", "tipologia", "descr_sint")).upper()
    regole = [
        (r"BENI CULTURALI|RESTAURO|CHIES|MUSEI|AREE ARCHEOLOGICHE|CULTO", "OG 2"),
        (r"STRADAL|STRADE|PONT|VIADOTT|PISTE CICLABIL|MARCIAPIED|TRASPORTO URBANO|PARCHEGG", "OG 3"),
        (r"RISORSE IDRICHE|ACQUE REFLUE|FOGNA|RETI IDRICHE|DEPURAZ|ACQUEDOTT|CAPTAZIONE|SERBATOI", "OG 6"),
        (r"MARITTIM|PORTI", "OG 7"),
        (r"CORSI D.ACQUA|REGIMAZIONE|ARGIN|IDRAULIC", "OG 8"),
        (r"PRODUZIONE +DI ENERGIA|FOTOVOLTAIC|FONTI RINNOVABILI", "OG 9"),
        (r"ILLUMINAZIONE PUBBLICA|DISTRIBUZIONE DI ENERGIA|TRASMISSIONE DI ENERGIA", "OG 10"),
        (r"SMALTIMENTO RIFIUTI|RACCOLTA DIFFERENZIATA|DISCARIC", "OG 12"),
        (r"DIFESA DEL SUOLO|DISSESTO|FRAN|CONSOLIDAMENTO", "OG 13"),
        (r"VERDE PUBBLICO|PARCHI|FORESTE|SITI NATURALI", "OS 24"),
        (r"IMPIANTISTICA|ANTINCENDIO|EFFICIENTAMENTO ENERGETICO|IMPIANTI PER L.EFFICIENZA", "OG 11"),
        (r"SCOLAST|SCUOL|ASILI|SANITARI|OSPEDAL|SPORT|PALESTR|ABITATIV|RESIDENZ|EDIFIC|SEDI|UFFICI|CIMITER|CASERM|"
         r"SOCIALI|DIREZIONALI|GIUDIZIARIE|SISMIC|TEATRI|BIBLIOTEC", "OG 1"),
    ]
    for rx, c in regole:
        if re.search(rx, s):
            return c
    return None


def pulisci(s):
    s = re.sub(r"\*+", " · ", s or "")
    s = re.sub(r"(\s·\s)+", " · ", s).strip(" ·")
    return re.sub(r"\s+", " ", s)[:400]


# ---------------------------------------------------------------- elenco dei lavori senza gara (ultimi 30 mesi)
righe = con.execute(f"""
SELECT cup, descr_sint, descr, struttura, costo, fin, regione, prov, comuni, ente, cf_ente, tente, tipologia, sottosettore, categoria,
       copertura, gen, fascia, prog_data, prog_n, n_reg
FROM u
WHERE costo >= 150000 AND stato = 'ATTIVO' AND lav_data IS NULL AND gen >= current_date - INTERVAL 30 MONTH
  AND gen <= current_date AND n_reg = 1
ORDER BY costo DESC""").fetchall()
cols = ["cup", "descr_sint", "descr", "struttura", "costo", "fin", "regione", "prov", "comuni", "ente", "cf_ente", "tente", "tipologia",
        "sottosettore", "categoria", "copertura", "gen", "fascia", "prog_data", "prog_n", "n_reg"]
vp = "indici/arrivo_visti.json.gz"
visti = json.load(gzip.open(vp, "rt")) if os.path.exists(vp) else {}
mese = OGGI.strftime("%Y-%m")
per_reg = {}
for r in righe:
    r = dict(zip(cols, r))
    eta = (OGGI.year - r["gen"].year) * 12 + OGGI.month - r["gen"].month
    p = prob(r["fascia"], eta)
    x = {"cup": r["cup"], "t": pulisci(r["descr_sint"] or r["descr"]), "d": pulisci(r["descr"]) if r["descr"] != r["descr_sint"] else "",
         "costo": round(r["costo"] or 0), "ente": r["ente"], "cf": r["cf_ente"], "tente": r["tente"],
         "prov": [p_ for p_ in (r["prov"] or []) if p_], "comuni": [c for c in (r["comuni"] or []) if c][:6],
         "tip": r["tipologia"], "sett": r["sottosettore"], "catint": r["categoria"], "cop": r["copertura"],
         "gen": str(r["gen"]), "eta": eta, "p12": p, "cat": cat_probabile(r),
         "prog": str(r["prog_data"]) if r["prog_data"] else None, "visto": visti.setdefault(r["cup"], mese)}
    per_reg.setdefault(r["regione"] or "ALTRO", []).append(x)
for reg, l in per_reg.items():
    slug = re.sub(r"[^a-z]+", "-", reg.lower()).strip("-")
    with gzip.open(f"indici/arrivo/{slug}.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"regione": reg, "generato": str(OGGI), "opencup_al": aggiornato, "cig_fino_al": str(FINE), "lavori": l}, f,
                  ensure_ascii=False, separators=(",", ":"))
    log("regione", reg, len(l), "lavori senza gara,", round(sum(x["costo"] for x in l) / 1e9, 2), "miliardi")
with gzip.open(vp, "wt") as f:
    json.dump(visti, f, separators=(",", ":"))
log("totale", len(righe))
