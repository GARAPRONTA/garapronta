"""Banca dati GaraPronta (gira sul server italiano, perché ANAC blocca gli IP esteri).
# rev 9: anagrafe di tutte le società (partecipanti ANAC); rev 8: anche imprese senza SOA; profili imprese contati per contratto (da sola / RTI / accordi quadro / applicativi)

Scarica i dataset aperti ANAC (CC BY-SA 4.0), li unisce con DuckDB e produce gli indici usati da email e schede:
  indici/ribassi.json.gz  -> per ente+categoria e per provincia+categoria: ribassi vincenti, offerte, ultimi esiti
  indici/enti.json.gz     -> nome ente normalizzato -> codice fiscale, provincia
"""
import gzip, json, os, re, subprocess, sys, time, urllib.request, zipfile
from datetime import date

import duckdb

B = "https://dati.anticorruzione.it/opendata/download/dataset"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
D = "/opt/garapronta/anac"
OUT = "/opt/garapronta/indici"
ANNI = [2023, 2024, 2025, 2026]
os.makedirs(D, exist_ok=True); os.makedirs(OUT, exist_ok=True); os.makedirs(f"{D}/csv", exist_ok=True)


def scarica(percorso, forza=False):
    nome = os.path.basename(percorso)
    dest = f"{D}/{nome}"
    if os.path.exists(dest) and os.path.getsize(dest) > 1000 and not forza:
        return dest
    for t in range(3):
        try:
            req = urllib.request.Request(f"{B}/{percorso}", headers={"user-agent": UA})
            with urllib.request.urlopen(req, timeout=900) as r, open(dest + ".tmp", "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            os.replace(dest + ".tmp", dest)
            return dest
        except Exception as e:
            print("  riprovo", nome, e, flush=True); time.sleep(10)
    return None


def estrai(zp):
    """Scompatta il CSV del file zip in csv/ (una volta sola)."""
    with zipfile.ZipFile(zp) as z:
        n = [x for x in z.namelist() if x.endswith(".csv")][0]
        dest = f"{D}/csv/{os.path.basename(zp)[:-4]}.csv"
        if not os.path.exists(dest):
            with z.open(n) as src, open(dest, "wb") as out:
                while True:
                    b = src.read(1 << 20)
                    if not b:
                        break
                    out.write(b)
        return dest


def norm(s):
    s = (s or "").upper()
    s = re.sub(r"[^A-Z0-9 ]", " ", s.replace("'", " "))
    return re.sub(r"\s+", " ", s).strip()


t0 = time.time()
print("== download", flush=True)
cig_csv = []
for anno in ANNI:
    for m in range(1, 13):
        z = scarica(f"cig-{anno}/filesystem/cig_csv_{anno}_{m:02d}.zip")
        if z:
            cig_csv.append(estrai(z))
print(f"  CIG: {len(cig_csv)} file mensili", flush=True)
ANNI_DATI = sorted({int(re.search(r"_(20\d\d)_\d\d\.csv$", f).group(1)) for f in cig_csv})   # solo gli anni davvero scaricati
print("  anni con dati:", ANNI_DATI, flush=True)
agg = estrai(scarica("aggiudicazioni/filesystem/aggiudicazioni_csv.zip", forza=True))
aggi = estrai(scarica("aggiudicatari/filesystem/aggiudicatari_csv.zip", forza=True))
cat = estrai(scarica("categorie-opera/filesystem/categorie-opera_csv.zip", forza=True))
att = scarica("attestazioni-soa-v2/filesystem/attestato_CKAN.csv", forza=True)
att_cat = scarica("attestazioni-soa-v2/filesystem/categorie_rilasciate_CKAN.csv", forza=True)
# partecipanti a tutte le gare (175 MB): si riscarica una volta a settimana
_pz = f"{D}/partecipanti_csv.zip"
part = estrai(scarica("partecipanti/filesystem/partecipanti_csv.zip",
                      forza=not os.path.exists(_pz) or time.time() - os.path.getmtime(_pz) > 6 * 86400))
print(f"  scaricato in {time.time() - t0:.0f}s", flush=True)

con = duckdb.connect(f"{D}/banca.duckdb")
con.execute("SET memory_limit='1200MB'; SET threads=2; SET temp_directory='/opt/garapronta/anac/tmp'; SET preserve_insertion_order=false")
OPZ = "delim=';', quote='\"', header=true, all_varchar=true, ignore_errors=true"

print("== tabelle", flush=True)
lista = ", ".join(f"'{x}'" for x in cig_csv)
colonne = {c[0].lower() for c in con.execute(f"DESCRIBE SELECT * FROM read_csv('{cig_csv[-1]}', {OPZ}) LIMIT 0").fetchall()}
print("  colonne CIG:", sorted(colonne), flush=True)
AQ = "any_value(cig_accordo_quadro)" if "cig_accordo_quadro" in colonne else "NULL"
MOD = "any_value(modalita_realizzazione)" if "modalita_realizzazione" in colonne else "NULL"
con.execute(f"""
CREATE OR REPLACE TABLE lavori AS
SELECT cig, any_value(cf_amministrazione_appaltante) cf, any_value(denominazione_amministrazione_appaltante) ente,
       any_value(provincia) provincia, any_value(TRY_CAST(importo_lotto AS DOUBLE)) importo,
       any_value(tipo_scelta_contraente) procedura, any_value(TRY_CAST(data_pubblicazione AS DATE)) data_pub,
       any_value(oggetto_lotto) oggetto, any_value(replace(sezione_regionale, 'SEZIONE REGIONALE ', '')) regione,
       {AQ}::VARCHAR aq, {MOD}::VARCHAR modalita
FROM read_csv([{lista}], {OPZ}, union_by_name=true)
WHERE oggetto_principale_contratto = 'LAVORI'
GROUP BY cig""")
print("  lavori:", con.execute("select count(*) from lavori").fetchone(), flush=True)
con.execute(f"""
CREATE OR REPLACE TABLE cat AS
SELECT cig, replace(any_value(id_categoria), ' ', '') cat
FROM read_csv('{cat}', {OPZ}) WHERE cod_tipo_categoria = 'P' AND cig IN (SELECT cig FROM lavori) GROUP BY cig""")
con.execute(f"""
CREATE OR REPLACE TABLE agg AS
SELECT cig, id_aggiudicazione id, TRY_CAST(ribasso_aggiudicazione AS DOUBLE) rib,
       TRY_CAST(numero_offerte_ammesse AS INTEGER) offerte, TRY_CAST(num_imprese_offerenti AS INTEGER) offerenti,
       TRY_CAST(num_imprese_invitate AS INTEGER) invitate, TRY_CAST(importo_aggiudicazione AS DOUBLE) imp_agg,
       TRY_CAST(data_aggiudicazione_definitiva AS DATE) data_agg, criterio_aggiudicazione criterio
FROM read_csv('{agg}', {OPZ})
WHERE esito = 'AGGIUDICATA' AND cig IN (SELECT cig FROM lavori)""")
con.execute(f"""
CREATE OR REPLACE TABLE vinc_righe AS
SELECT id_aggiudicazione id, codice_fiscale cf_imp, denominazione
FROM read_csv('{aggi}', {OPZ}) WHERE id_aggiudicazione IN (SELECT id FROM agg)""")
con.execute("""CREATE OR REPLACE TABLE vinc AS
SELECT id, string_agg(DISTINCT denominazione, ' + ') vincitori, min(cf_imp) cf_imp FROM vinc_righe GROUP BY id""")

# Gare con concorrenza vera (no affidamenti diretti), ribasso plausibile
con.execute("""
CREATE OR REPLACE TABLE esiti AS
SELECT l.cig, l.cf, l.ente, l.provincia, l.regione, c.cat, l.importo, l.procedura, l.oggetto, a.rib, a.offerte, a.offerenti,
       a.invitate, a.imp_agg, a.data_agg, a.criterio, v.vincitori
FROM agg a JOIN lavori l USING (cig) LEFT JOIN cat c USING (cig) LEFT JOIN vinc v ON v.id = a.id
WHERE a.rib > 0 AND a.rib < 60 AND l.procedura NOT ILIKE '%AFFIDAMENTO DIRETTO%'""")
print("  esiti con ribasso:", con.execute("select count(*), count(distinct cf), median(rib) from esiti").fetchone(), flush=True)


def stats(chiave):
    q = f"""
    SELECT {chiave}, cat, count(*) n, round(median(rib), 2) med, round(quantile_cont(rib, 0.25), 2) p25,
           round(quantile_cont(rib, 0.75), 2) p75, round(avg(coalesce(offerenti, offerte)), 1) offerenti,
           max(data_agg) ultima,
           list(struct_pack(d := strftime(data_agg, '%Y-%m'), i := round(coalesce(importo, 0)), r := round(rib, 2),
                            o := coalesce(offerenti, offerte), v := left(coalesce(vincitori, ''), 70),
                            g := left(coalesce(oggetto, ''), 90)) ORDER BY data_agg DESC)[1:6] ultime
    FROM esiti WHERE cat IS NOT NULL AND {chiave} IS NOT NULL GROUP BY {chiave}, cat HAVING count(*) >= 1"""
    return con.execute(q).fetchall()


print("== indici", flush=True)
ind = {"generato": str(date.today()), "fonte": "ANAC open data (CC BY-SA 4.0): cig, categorie-opera, aggiudicazioni, aggiudicatari",
       "anni": ANNI_DATI, "ente": {}, "provincia": {}, "regione": {}, "italia": {}}
for row in stats("cf"):
    cf, c, n, med, p25, p75, off, ult, ultime = row
    ind["ente"].setdefault(cf, {})[c] = {"n": n, "med": med, "p25": p25, "p75": p75, "off": off, "ultime": ultime}
for row in stats("provincia"):
    pr, c, n, med, p25, p75, off, ult, ultime = row
    ind["provincia"].setdefault(pr, {})[c] = {"n": n, "med": med, "p25": p25, "p75": p75, "off": off}
for row in stats("regione"):
    rg, c, n, med, p25, p75, off, ult, ultime = row
    ind["regione"].setdefault(rg, {})[c] = {"n": n, "med": med, "p25": p25, "p75": p75, "off": off}
for row in stats("'IT'"):
    _, c, n, med, p25, p75, off, ult, ultime = row
    ind["italia"][c] = {"n": n, "med": med, "p25": p25, "p75": p75, "off": off}
# ---- mappa degli enti bersaglio: chi affida lavori senza gara o con inviti, per regione e categoria
con.execute("""
CREATE OR REPLACE TABLE target AS
WITH t AS (
  SELECT l.cf, l.ente, l.provincia, l.regione, c.cat, l.importo, l.procedura, a.data_agg, l.data_pub, v.cf_imp,
         a.invitate, coalesce(a.offerenti, a.offerte) n_off,
         CASE WHEN l.procedura ILIKE '%AFFIDAMENTO DIRETTO%' THEN 'diretto'
              WHEN l.procedura ILIKE '%NEGOZIATA%' THEN 'negoziata' ELSE 'altro' END tipo
  FROM lavori l JOIN cat c USING (cig) LEFT JOIN agg a USING (cig) LEFT JOIN vinc v ON v.id = a.id
  WHERE l.cf IS NOT NULL AND c.cat IS NOT NULL)
SELECT regione, cat, cf, any_value(ente) ente, any_value(provincia) prov,
       count(*) FILTER (WHERE tipo = 'diretto') diretti, count(*) FILTER (WHERE tipo = 'negoziata') negoziate,
       count(*) totale, round(sum(importo) FILTER (WHERE tipo IN ('diretto', 'negoziata'))) valore,
       count(DISTINCT cf_imp) imprese, count(cf_imp) con_vincitore,
       mode(month(coalesce(data_pub, data_agg))) FILTER (WHERE tipo IN ('diretto', 'negoziata')) mese_picco,
       round(median(invitate) FILTER (WHERE tipo = 'negoziata' AND invitate > 0)) inv_med,
       round(median(n_off) FILTER (WHERE tipo = 'negoziata' AND n_off > 0)) off_med
FROM t GROUP BY regione, cat, cf""")
con.execute("""CREATE OR REPLACE TABLE conc AS
SELECT cf, cat, max(n) top_n FROM (
  SELECT l.cf, c.cat, v.cf_imp, count(*) n FROM lavori l JOIN cat c USING (cig) JOIN agg a USING (cig) JOIN vinc v ON v.id = a.id
  WHERE v.cf_imp IS NOT NULL GROUP BY 1, 2, 3) GROUP BY 1, 2""")
mappa = {}
for rg, c, cf, ente, prov, dir_, neg, tot, val, imp, conv, mese, top, inv, offm in con.execute("""
  SELECT t.regione, t.cat, t.cf, t.ente, t.prov, t.diretti, t.negoziate, t.totale, t.valore, t.imprese, t.con_vincitore,
         t.mese_picco, k.top_n, t.inv_med, t.off_med FROM target t LEFT JOIN conc k USING (cf, cat)
  WHERE t.diretti + t.negoziate >= 2 ORDER BY t.diretti + t.negoziate DESC""").fetchall():
    lst = mappa.setdefault(rg or "?", {}).setdefault(c, [])
    if len(lst) < 40:
        lst.append({"cf": cf, "ente": ente, "prov": prov, "dir": dir_, "neg": neg, "val": val, "imp": imp,
                    "conv": conv, "top": top, "mese": mese, "inv": inv, "off": offm})
with gzip.open(f"{OUT}/mappa_enti.json.gz", "wt", encoding="utf-8") as f:
    json.dump({"generato": str(date.today()), "anni": ANNI, "regioni": mappa}, f, ensure_ascii=False, separators=(",", ":"), default=str)
print("  mappa enti: regioni", len(mappa), "· righe", sum(len(v) for r in mappa.values() for v in r.values()), flush=True)

# ---- trova partner: imprese con attestazione SOA valida, per provincia e categoria, con le gare vinte
OPZ2 = "delim=';', header=true, all_varchar=true, ignore_errors=true"
print("  stati attestazioni:", con.execute(f"SELECT ATA_attestato_stato, count(*) FROM read_csv('{att}', {OPZ2}) GROUP BY 1 ORDER BY 2 DESC").fetchall(), flush=True)
con.execute(f"""
CREATE OR REPLACE TABLE soa AS
SELECT a.ATA_impresa_codiceFiscale cf_imp, any_value(a.ATA_impresa_denominazione) nome, any_value(a.ATA_provincia_nome) prov,
       replace(c.ATCR_categoria, ' ', '') cat, max(c.ATCR_classifica) classe
FROM read_csv('{att}', {OPZ2}) a JOIN read_csv('{att_cat}', {OPZ2}) c ON c."_idAttestazione" = a."_idAttestazione"
WHERE a.ATA_attestato_stato = 'PUBBLICO'
  AND try_strptime(a.ATA_attestato_dataScadenzaValiditaQuinquennale, '%Y-%m-%d') >= current_date
GROUP BY 1, 4""")
con.execute("""CREATE OR REPLACE TABLE vittorie AS
SELECT v.cf_imp, count(*) n
FROM vinc_righe v JOIN agg a ON a.id = v.id GROUP BY 1""")
con.execute("""CREATE OR REPLACE TABLE vitt_cat AS
SELECT v.cf_imp, c.cat, count(*) n FROM vinc_righe v JOIN agg a ON a.id = v.id JOIN cat c ON c.cig = a.cig GROUP BY 1, 2""")
partner = {}
for prov, c, cf_imp, nome, classe, vt, vc in con.execute("""
  SELECT s.prov, s.cat, s.cf_imp, s.nome, s.classe, coalesce(t.n, 0), coalesce(k.n, 0)
  FROM soa s LEFT JOIN vittorie t USING (cf_imp) LEFT JOIN vitt_cat k ON k.cf_imp = s.cf_imp AND k.cat = s.cat
  WHERE s.prov IS NOT NULL
  QUALIFY row_number() OVER (PARTITION BY s.prov, s.cat ORDER BY coalesce(k.n, 0) DESC, coalesce(t.n, 0) DESC) <= 15""").fetchall():
    partner.setdefault(prov, {}).setdefault(c, []).append({"cf": cf_imp, "nome": nome, "cl": classe, "v": vt, "vc": vc})
with gzip.open(f"{OUT}/partner.json.gz", "wt", encoding="utf-8") as f:
    json.dump({"generato": str(date.today()), "fonte": "ANAC attestazioni SOA e aggiudicatari (CC BY-SA 4.0)", "province": partner},
              f, ensure_ascii=False, separators=(",", ":"))
print("  partner: province", len(partner), "· imprese SOA valide", con.execute("select count(distinct cf_imp) from soa").fetchone(), flush=True)

# ---- profilo pubblico delle imprese con SOA (solo partita IVA di 11 cifre: niente ditte individuali col codice fiscale personale)
#      per l'anteprima "scrivi la tua partita IVA" del sito: SOA, gare vinte, ribasso medio, enti, chi vince nelle stesse gare
try:
    con.execute("""CREATE OR REPLACE TABLE imp AS SELECT * FROM soa WHERE regexp_full_match(cf_imp, '[0-9]{11}')""")
    prov_reg = dict(con.execute("SELECT upper(trim(provincia)), any_value(regione) FROM lavori WHERE provincia IS NOT NULL GROUP BY 1").fetchall())
    vinte = {}
    # Ogni contratto (CIG) una volta sola. Si separano: vinti da sola; vinti in raggruppamento (l'importo è dell'intero RTI,
    # non la quota dell'impresa); accordi quadro (l'importo è il tetto massimo, non lavoro certo); contratti applicativi
    # (ordini dentro un accordo quadro già vinto: non sono gare nuove).
    # Regole uguali per tutte le imprese:
    #  - ordine dentro un accordo quadro (non è una gara nuova): CIG collegato a un accordo quadro, oppure ODL/ODA/ordinativo,
    #    oppure testo che parla di accordo quadro insieme a applicativo/attuativo/adesione/"in emissione"/"su AQ"/"C.A. n."
    #  - importo: quello di aggiudicazione se plausibile (non oltre 1,5 volte la base), altrimenti la base di gara
    #  - importo incompatibile con la SOA dell'impresa (da sola oltre 10 volte la classifica massima) = errore di registrazione:
    #    il contratto resta, l'importo no
    #  - stesso ente, stesso importo, stesso oggetto = stesso lavoro registrato due volte: si tiene una volta
    #  - date future = errore di registrazione: senza data
    con.execute(r"""CREATE OR REPLACE MACRO eur_cl(c) AS CASE upper(replace(replace(c, ' ', ''), '-', ''))
        WHEN 'I' THEN 258000 WHEN 'II' THEN 516000 WHEN 'III' THEN 1033000 WHEN 'IIIBIS' THEN 1500000 WHEN 'IV' THEN 2582000
        WHEN 'IVBIS' THEN 3500000 WHEN 'V' THEN 5165000 WHEN 'VI' THEN 10329000 WHEN 'VII' THEN 15494000 WHEN 'VIII' THEN 1e12 ELSE 0 END""")
    for (cf_imp, contratti, soli, rti, aq, app, tot_soli, tot_rti, rib, enti, ultime, recenti) in con.execute(r"""
      WITH k AS (SELECT id, count(DISTINCT cf_imp) k FROM vinc_righe GROUP BY id),
      cap AS (SELECT cf_imp, max(eur_cl(classe)) * 1.2 cap FROM imp GROUP BY 1),
      x AS (SELECT DISTINCT v.cf_imp, a.cig, a.rib, CASE WHEN a.data_agg <= current_date THEN a.data_agg END data_agg, l.ente, l.oggetto, k.k > 1 rti,
                   CASE WHEN a.imp_agg > 0 AND (coalesce(l.importo, 0) <= 0 OR a.imp_agg <= l.importo * 1.5) THEN a.imp_agg
                        WHEN l.importo > 0 THEN l.importo END val0,
                   (coalesce(trim(l.aq), '') NOT IN ('', 'NULL', 'null')
                    OR regexp_matches(l.oggetto, '\b(ODL|ODA|ORDINATIVO)\b|\bORDINE\s+(DI\s+LAVOR|ATTUATIV|APPLICATIV)|ATTUATIVO\s+SU\s+CQ|\bAPPLICATIVO\s+N', 'i')
                    OR (regexp_matches(l.oggetto, 'ACCORDO\s+QUADRO|A\.\s?Q\.|\bAQ\b', 'i')
                        AND regexp_matches(l.oggetto, 'APPLICATIV|ATTUATIV|ADESIONE|IN EMISSIONE|\bSU\s+(L.)?A\.?\s?Q|DERIVAT|SPECIFIC|\bC\.?\s?A\.?\s*N|INCARICO', 'i'))
                    OR regexp_matches(l.oggetto, 'CONTRATT[OI]\s+(APPLICATIV|ATTUATIV)', 'i')) app,
                   (l.modalita ILIKE '%ACCORDO QUADRO%' OR regexp_matches(l.oggetto, 'ACCORDO\s+QUADRO|A\.\s?Q\.|\bAQ\b', 'i')) aq0,
                   coalesce(cap0.cap, dflt.cap) cap
            FROM vinc_righe v JOIN agg a ON a.id = v.id JOIN lavori l ON l.cig = a.cig JOIN k ON k.id = a.id
                 LEFT JOIN (SELECT cf_imp, coalesce(cap, 180000) cap FROM cap) cap0 ON cap0.cf_imp = v.cf_imp
                 CROSS JOIN (SELECT 180000 cap) dflt
            WHERE regexp_full_match(v.cf_imp, '[0-9]{11}')),
      x2 AS (SELECT *, aq0 AND NOT app aq,
                    CASE WHEN val0 > 3e9 THEN NULL
                         WHEN NOT rti AND NOT (aq0 AND NOT app) AND val0 > greatest(cap * 10, 20e6) THEN NULL ELSE val0 END val
             FROM x),
      y0 AS (SELECT * FROM x2 QUALIFY row_number() OVER (PARTITION BY cf_imp, cig ORDER BY data_agg DESC NULLS LAST) = 1),
      y AS (SELECT * FROM y0 QUALIFY val IS NULL OR row_number() OVER (
              PARTITION BY cf_imp, left(regexp_replace(upper(ente), '[^A-Z]', '', 'g'), 20), round(val),
                           left(regexp_replace(upper(oggetto), '[^A-Z]', '', 'g'), 40) ORDER BY data_agg DESC NULLS LAST) = 1)
      SELECT cf_imp,
             count(*) FILTER (WHERE NOT app),
             count(*) FILTER (WHERE NOT app AND NOT aq AND NOT rti),
             count(*) FILTER (WHERE NOT app AND NOT aq AND rti),
             count(*) FILTER (WHERE aq),
             count(*) FILTER (WHERE app),
             round(sum(val) FILTER (WHERE NOT app AND NOT aq AND NOT rti)),
             round(sum(val) FILTER (WHERE NOT app AND NOT aq AND rti)),
             round(avg(rib) FILTER (WHERE rib > 0 AND rib < 60 AND NOT app), 1),
             (list(ente ORDER BY data_agg DESC) FILTER (WHERE NOT app))[1:40],
             (list(struct_pack(d := strftime(data_agg, '%Y-%m-%d'), e := left(ente, 60), o := left(oggetto, 110), i := round(val),
                               r := round(rib, 2), t := CASE WHEN aq THEN 'aq' WHEN rti THEN 'rti' ELSE '' END)
                   ORDER BY data_agg DESC NULLS LAST) FILTER (WHERE NOT app))[1:8],
             list(cig) FILTER (WHERE data_agg >= DATE '2025-06-01' OR data_agg IS NULL)
      FROM y GROUP BY 1""").fetchall():
        top_enti = [e for e, _ in __import__("collections").Counter(enti or []).most_common(3)]
        vinte[cf_imp] = {"n": contratti, "soli": soli, "rti": rti, "aq": aq, "app": app, "tot": tot_soli, "tot_rti": tot_rti,
                         "rib": rib, "enti": top_enti, "ultime": ultime, "cig": recenti or [], "fonte_fino": None}
    fino = con.execute("SELECT strftime(max(data_agg), '%Y-%m-%d') FROM agg WHERE data_agg <= current_date").fetchone()[0]
    for v in vinte.values():
        v["fonte_fino"] = fino
    print("  aggiudicazioni ANAC fino al", fino, flush=True)
    conc_imp = {}
    for cf_imp, wcf, nome, n in con.execute("""
      WITH f AS (SELECT DISTINCT cf_imp, upper(trim(prov)) p, cat FROM imp),
           w AS (SELECT upper(trim(l.provincia)) p, c.cat, v.cf_imp wcf, any_value(v.denominazione) nome, count(*) n
                 FROM vinc_righe v JOIN agg a ON a.id = v.id JOIN lavori l ON l.cig = a.cig JOIN cat c ON c.cig = a.cig
                 WHERE a.rib > 0 GROUP BY 1, 2, 3)
      SELECT f.cf_imp, w.wcf, any_value(w.nome), sum(w.n) n FROM f JOIN w ON w.p = f.p AND w.cat = f.cat
      WHERE w.wcf <> f.cf_imp GROUP BY 1, 2
      QUALIFY row_number() OVER (PARTITION BY f.cf_imp ORDER BY sum(w.n) DESC) <= 3""").fetchall():
        conc_imp.setdefault(cf_imp, []).append({"nome": (nome or "")[:70], "n": int(n)})
    imprese = {}
    for cf_imp, nome, prov, cat, classe in con.execute("SELECT cf_imp, nome, prov, cat, classe FROM imp ORDER BY cf_imp, cat").fetchall():
        x = imprese.setdefault(cf_imp, {"nome": nome, "prov": prov, "reg": prov_reg.get((prov or "").upper().strip()), "soa": []})
        x["soa"].append([cat, classe])
    # estremi dell'attestazione in corso (numero, organismo, rilascio, scadenze): servono all'iscrizione con la sola partita IVA,
    # così l'impresa non deve ricopiarli a mano. Sono dati pubblici ANAC.
    try:
        for cf_imp, num, cod, org, ril, s3, s5 in con.execute(f"""
          SELECT ATA_impresa_codiceFiscale, ATA_attestato_numero, ATA_attestato_codiceSoa, ATA_soa_denominazione,
                 ATA_attestato_dataRilascioAttestazioneInCorso, ATA_attestato_dataScadenzaValiditaTriennale, ATA_attestato_dataScadenzaValiditaQuinquennale
          FROM read_csv('{att}', {OPZ2})
          WHERE ATA_attestato_stato = 'PUBBLICO' AND try_strptime(ATA_attestato_dataScadenzaValiditaQuinquennale, '%Y-%m-%d') >= current_date
          QUALIFY row_number() OVER (PARTITION BY ATA_impresa_codiceFiscale ORDER BY ATA_attestato_dataRilascioAttestazioneInCorso DESC NULLS LAST) = 1""").fetchall():
            if cf_imp in imprese:
                imprese[cf_imp]["att"] = {"n": "/".join(x for x in (num, cod) if x), "org": org, "ril": ril, "s3": s3, "s5": s5}
        print("  attestazioni con estremi:", sum(1 for x in imprese.values() if "att" in x), flush=True)
    except Exception as ex:
        print("  estremi delle attestazioni non letti:", repr(ex)[:200], flush=True)
    # imprese senza SOA (lavori sotto i 150.000 €): stessi dati, la zona è quella dove hanno lavorato di più
    for cf_imp, nome, prov, cats in con.execute("""
      WITH w AS (SELECT v.cf_imp, any_value(v.denominazione) nome, upper(trim(l.provincia)) p, c.cat, count(*) n
                 FROM vinc_righe v JOIN agg a ON a.id = v.id JOIN lavori l ON l.cig = a.cig LEFT JOIN cat c ON c.cig = a.cig
                 WHERE regexp_full_match(v.cf_imp, '[0-9]{11}') AND v.cf_imp NOT IN (SELECT cf_imp FROM imp) GROUP BY 1, 3, 4)
      SELECT cf_imp, any_value(nome), arg_max(p, n), list(DISTINCT cat ORDER BY cat) FILTER (WHERE cat IS NOT NULL)
      FROM w GROUP BY 1""").fetchall():
        if cf_imp in vinte:
            imprese[cf_imp] = {"nome": nome, "prov": prov, "reg": prov_reg.get((prov or "").upper().strip()), "soa": []}
    cat_v = {}
    for cf_imp, cat, n in con.execute("""SELECT v.cf_imp, c.cat, count(DISTINCT a.cig) n FROM vinc_righe v JOIN agg a ON a.id = v.id
                                        JOIN cat c ON c.cig = a.cig WHERE regexp_full_match(v.cf_imp, '[0-9]{11}') GROUP BY 1, 2""").fetchall():
        cat_v.setdefault(cf_imp, []).append((cat, n))
    for cf_imp, x in imprese.items():
        if cf_imp in cat_v:
            x["cat_v"] = [[c, n] for c, n in sorted(cat_v[cf_imp], key=lambda t: -t[1])[:6]]
        if cf_imp in vinte:
            x["vinte"] = vinte[cf_imp]
        if cf_imp in conc_imp:
            x["conc"] = conc_imp[cf_imp]
    with gzip.open(f"{OUT}/imprese.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"generato": str(date.today()), "fonte": "ANAC attestazioni SOA, aggiudicazioni e aggiudicatari (CC BY-SA 4.0)", "imprese": imprese},
                  f, ensure_ascii=False, separators=(",", ":"), default=str)
    print("  profili imprese:", len(imprese), "· con gare vinte:", sum(1 for x in imprese.values() if "vinte" in x),
          "· con concorrenti:", sum(1 for x in imprese.values() if "conc" in x), "· regione trovata:",
          sum(1 for x in imprese.values() if x["reg"]), flush=True)
except Exception as ex:
    print("  profili imprese NON fatti:", ex, flush=True)

# ---- anagrafe: tutte le società (partita IVA di 11 cifre) che hanno partecipato a gare pubbliche o hanno avuto una SOA,
#      per dare nome, provincia e numeri a qualunque partita IVA scritta nella home, anche se non ha mai vinto
try:
    t1 = time.time()
    con.execute(f"""CREATE OR REPLACE TABLE part AS
      SELECT codice_fiscale cf, any_value(denominazione) nome, count(DISTINCT cig) n_tutte,
             count(DISTINCT cig) FILTER (WHERE cig IN (SELECT cig FROM lavori)) n_lav
      FROM read_csv('{part}', {OPZ}) WHERE regexp_full_match(codice_fiscale, '[0-9]{{11}}') GROUP BY 1""")
    prov_lav = dict(con.execute(f"""SELECT cf, arg_max(prov, k) FROM (
        SELECT p.codice_fiscale cf, upper(trim(l.provincia)) prov, count(*) k
        FROM read_csv('{part}', {OPZ}) p JOIN lavori l ON l.cig = p.cig
        WHERE regexp_full_match(p.codice_fiscale, '[0-9]{{11}}') AND l.provincia IS NOT NULL GROUP BY 1, 2) GROUP BY 1""").fetchall())
    cat_part = {}
    for cf, cats in con.execute(f"""SELECT cf, list(cat ORDER BY k DESC)[1:3] FROM (
        SELECT p.codice_fiscale cf, c.cat, count(*) k FROM read_csv('{part}', {OPZ}) p JOIN cat c ON c.cig = p.cig
        WHERE regexp_full_match(p.codice_fiscale, '[0-9]{{11}}') GROUP BY 1, 2) GROUP BY 1""").fetchall():
        cat_part[cf] = [c for c in cats if c]
    OPZ2b = "delim=';', header=true, all_varchar=true, ignore_errors=true"
    soa_tutte = {cf: (nome, prov, stato) for cf, nome, prov, stato in con.execute(f"""
        SELECT ATA_impresa_codiceFiscale, any_value(ATA_impresa_denominazione), any_value(ATA_provincia_nome),
               max(ATA_attestato_stato) FROM read_csv('{att}', {OPZ2b}) WHERE regexp_full_match(ATA_impresa_codiceFiscale, '[0-9]{{11}}') GROUP BY 1""").fetchall()}
    anag = {}
    for cf, nome, n_tutte, n_lav in con.execute("SELECT cf, nome, n_tutte, n_lav FROM part").fetchall():
        anag[cf] = [re.sub(r"\s+", " ", nome or "").strip()[:80], prov_lav.get(cf), n_tutte, n_lav, cat_part.get(cf) or []]
    for cf, (nome, prov, stato) in soa_tutte.items():
        x = anag.setdefault(cf, [re.sub(r"\s+", " ", nome or "").strip()[:80], None, 0, 0, []])
        x[1] = prov or x[1]
    with gzip.open(f"{OUT}/anagrafe.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"generato": str(date.today()), "fonte": "ANAC partecipanti e attestazioni SOA (CC BY-SA 4.0)", "imprese": anag}, f,
                  ensure_ascii=False, separators=(",", ":"))
    print(f"  anagrafe: {len(anag)} società · con SOA (anche scadute): {len(soa_tutte)} · in {time.time() - t1:.0f}s", flush=True)
except Exception as ex:
    print("  anagrafe NON fatta:", ex, flush=True)

# ---- ribassi su gare simili: categoria + fascia d'importo + criterio, a diversi livelli di zona
print("  criteri:", con.execute("SELECT criterio, count(*) FROM esiti GROUP BY 1 ORDER BY 2 DESC LIMIT 8").fetchall(), flush=True)
con.execute("""CREATE OR REPLACE TABLE esiti2 AS SELECT *,
  CASE WHEN importo < 150000 THEN 'f1' WHEN importo < 1000000 THEN 'f2' WHEN importo < 5382000 THEN 'f3' ELSE 'f4' END fascia,
  CASE WHEN criterio ILIKE '%MINOR PREZZO%' OR criterio ILIKE '%PREZZO PI%BASSO%' THEN 'prezzo'
       WHEN criterio ILIKE '%VANTAGGIOSA%' THEN 'oepv' END crit
FROM esiti WHERE cat IS NOT NULL AND importo > 0""")
simili = {}
LIVELLI = [("E", "cf"), ("P", "provincia"), ("R", "regione"), ("I", "'IT'")]
for sig, col in LIVELLI:
    for extra in (", fascia, crit", ", fascia", ""):
        filtro = "AND crit IS NOT NULL" if "crit" in extra else ""
        q = f"""SELECT {col} k, cat{extra}, count(*) n, round(median(rib), 2), round(quantile_cont(rib, 0.25), 2),
                       round(quantile_cont(rib, 0.75), 2), round(avg(coalesce(offerenti, offerte)), 1),
                       list(struct_pack(d := strftime(data_agg, '%Y-%m'), i := round(coalesce(importo, 0)), r := round(rib, 2),
                            o := coalesce(offerenti, offerte), v := left(coalesce(vincitori, ''), 70), g := left(coalesce(oggetto, ''), 90))
                            ORDER BY data_agg DESC)[1:6]
                FROM esiti2 WHERE {col} IS NOT NULL {filtro} GROUP BY ALL HAVING count(*) >= 3"""
        for row in con.execute(q).fetchall():
            row = list(row)
            k, c = row[0], row[1]
            dims = row[2:2 + extra.count(",")]
            n, med, p25, p75, off, ult = row[2 + extra.count(","):]
            chiave = "|".join([sig, str(k), c] + [str(x) for x in dims])
            simili[chiave] = {"n": n, "med": med, "p25": p25, "p75": p75, "off": off,
                              **({"ultime": ult} if sig == "E" else {})}
ind["simili"] = simili
print("  chiavi gare simili:", len(simili), flush=True)

# ---- concorrenza: chi vince più spesso e quante offerte arrivano, per ente+categoria e provincia+categoria (ultimi 36 mesi)
conc = {}
for sig, col in (("E", "cf"), ("P", "provincia")):
    q = f"""WITH x AS (SELECT {col} k, cat, coalesce(vincitori, '') v, offerenti, offerte, data_agg FROM esiti2
                   WHERE {col} IS NOT NULL AND data_agg >= current_date - INTERVAL 36 MONTH),
         t AS (SELECT k, cat, count(*) n, round(median(coalesce(offerenti, offerte)), 0) off_med,
                      count(DISTINCT v) FILTER (WHERE v <> '') diversi FROM x GROUP BY 1, 2 HAVING count(*) >= 4),
         w AS (SELECT k, cat, v, count(*) vinte, row_number() OVER (PARTITION BY k, cat ORDER BY count(*) DESC, max(data_agg) DESC) rn
               FROM x WHERE v <> '' GROUP BY 1, 2, 3)
         SELECT t.k, t.cat, t.n, t.off_med, t.diversi,
                list(struct_pack(v := left(w.v, 70), n := w.vinte) ORDER BY w.rn) FILTER (WHERE w.v IS NOT NULL)
         FROM t LEFT JOIN w ON w.k = t.k AND w.cat = t.cat AND w.rn <= 3 AND w.vinte >= 2 GROUP BY ALL"""
    for k, c, n, off, diversi, top in con.execute(q).fetchall():
        conc[f"{sig}|{k}|{c}"] = {"n": n, "off": off, "diversi": diversi, "top": top or []}
ind["conc"] = conc
print("  chiavi concorrenza:", len(conc), flush=True)

enti = {}
for cf, nome, prov in con.execute("SELECT cf, any_value(ente), any_value(provincia) FROM lavori WHERE cf IS NOT NULL GROUP BY cf").fetchall():
    enti[norm(nome)] = {"cf": cf, "prov": prov}
with gzip.open(f"{OUT}/ribassi.json.gz", "wt", encoding="utf-8") as f:
    json.dump(ind, f, ensure_ascii=False, separators=(",", ":"), default=str)
with gzip.open(f"{OUT}/enti.json.gz", "wt", encoding="utf-8") as f:
    json.dump(enti, f, ensure_ascii=False, separators=(",", ":"))
print(f"  enti con statistiche: {len(ind['ente'])} · province: {len(ind['provincia'])} · nomi enti: {len(enti)}")
print("  file:", {x: os.path.getsize(f'{OUT}/{x}') // 1024 for x in os.listdir(OUT)}, "KB")
print(f"== fatto in {time.time() - t0:.0f}s", flush=True)
