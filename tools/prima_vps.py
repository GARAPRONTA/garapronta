"""Dal server italiano, come GaraPronta (dall'estero questi siti non rispondono). Uso: prima_vps.py opencup | halley
opencup: opere con codice (OpenCUP, open data) di Abruzzo e Lazio dal 2022, tutte le nature (anche 'studi e progettazioni') -> indici/opencup_al.parquet
halley : albi pretori dei comuni che usano Halley (pagina pubblica dell'albo, una richiesta al secondo)            -> anac/tmp/halley.json"""
import glob, html, json, os, re, shutil, sys, time, urllib.parse, urllib.request, zipfile
B = "/opt/garapronta"
UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) dati e atti pubblici"}
T0 = time.time()
cosa = sys.argv[1] if len(sys.argv) > 1 else ""


def apri(u, t=60):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t) as r:
        return r.read()


if cosa == "opencup":
    import duckdb
    OC = f"{B}/indici/opencup_al.parquet"
    if os.path.exists(OC) and time.time() - os.path.getmtime(OC) < 10 * 86400:
        print("opencup_al già presente", os.path.getsize(OC)); sys.exit(0)
    T = f"{B}/anac/tmp/oc2"; os.makedirs(T, exist_ok=True)
    con = duckdb.connect(); con.execute(f"SET memory_limit='1200MB'; SET threads=2; SET temp_directory='{B}/anac/tmp'; SET preserve_insertion_order=false")
    COLS = ["CUP", "COSTO_PROGETTO", "FINANZIAMENTO_PROGETTO", "REGIONE", "SIGLA_PROVINCIA", "COMUNE", "SOGGETTO_TITOLARE", "PIVA_CODFISCALE_SOG_TITOLARE", "SOTTOCATEGORIA_SOGGETTO",
            "CODICE_NATURA_INTERVENTO", "NATURA_INTERVENTO", "TIPOLOGIA_INTERVENTO", "SETTORE_INTERVENTO", "SOTTOSETTORE_INTERVENTO", "CATEGORIA_INTERVENTO", "COPERTURA_FINANZIARIA",
            "DESCRIZIONE_SINTETICA_CUP", "DATA_GENERAZIONE_CUP", "DATA_CHIUSURA_REVOCA", "STATO_PROGETTO", "ANNO_DECISIONE"]
    con.execute("CREATE TABLE oc (" + ", ".join(c + " VARCHAR" for c in COLS) + ")")
    agg = None
    for ar in ["centro", "sud"]:
        base = f"https://www.opencup.gov.it/portale/web/opencup/dettaglio-opendata-{ar}"
        t = apri(base, 120).decode("utf-8", "replace")
        m = re.search(r"Dati aggiornati al:?\s*([\d-]{10})", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)))
        agg = agg or (m.group(1) if m else None)
        zu = [l for l in re.findall(r'''href=["']([^"']+\.zip[^"']*)["']''', t) if "Csv" in l][0]
        zu = urllib.parse.urljoin(base, zu.replace("&amp;", "&"))
        zp = f"{T}/{ar}.zip"
        with urllib.request.urlopen(urllib.request.Request(zu, headers=UA), timeout=1800) as r, open(zp, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 22)
        z = zipfile.ZipFile(zp)
        for n in sorted(x for x in z.namelist() if x.lower().endswith(".csv")):
            z.extract(n, T); f = f"{T}/{n}"
            opz = "delim=';', header=true, all_varchar=true, ignore_errors=true, quote='\"', strict_mode=false"
            have = {d[0] for d in con.execute(f"SELECT * FROM read_csv('{f}', {opz}) LIMIT 0").description}
            sel = ", ".join(c if c in have else f"NULL AS {c}" for c in COLS)
            con.execute(f"INSERT INTO oc SELECT {sel} FROM read_csv('{f}', {opz}) WHERE upper(REGIONE) IN ('ABRUZZO', 'LAZIO') AND right(DATA_GENERAZIONE_CUP, 4) >= '2016'")
            os.remove(f)
        os.remove(zp)
        print("OpenCUP", ar, con.execute("SELECT count(*) FROM oc").fetchone(), f"{time.time() - T0:.0f}s", flush=True)
        time.sleep(5)
    con.execute(f"""COPY (SELECT CUP cup, max(TRY_CAST(COSTO_PROGETTO AS DOUBLE)) costo, max(TRY_CAST(FINANZIAMENTO_PROGETTO AS DOUBLE)) fin, any_value(REGIONE) regione,
        list(DISTINCT SIGLA_PROVINCIA) prov, list(DISTINCT COMUNE) comune, any_value(SOGGETTO_TITOLARE) ente, any_value(PIVA_CODFISCALE_SOG_TITOLARE) cf, any_value(SOTTOCATEGORIA_SOGGETTO) tipo_ente,
        any_value(CODICE_NATURA_INTERVENTO) natura, any_value(NATURA_INTERVENTO) natura_d, any_value(TIPOLOGIA_INTERVENTO) tip, any_value(SETTORE_INTERVENTO) sett, any_value(SOTTOSETTORE_INTERVENTO) sotto,
        any_value(CATEGORIA_INTERVENTO) categ, any_value(COPERTURA_FINANZIARIA) cop, any_value(left(DESCRIZIONE_SINTETICA_CUP, 260)) descr, min(TRY_STRPTIME(DATA_GENERAZIONE_CUP, '%d-%b-%Y'))::DATE gen,
        any_value(DATA_CHIUSURA_REVOCA) chiusa, any_value(STATO_PROGETTO) stato FROM oc GROUP BY 1) TO '{OC}' (FORMAT parquet, COMPRESSION zstd)""")
    print("OpenCUP aggiornato al", agg, con.execute(f"SELECT count(*), max(gen) FROM '{OC}'").fetchone())
    print("nature", con.execute(f"SELECT natura, natura_d, count(*) FROM '{OC}' GROUP BY 1,2 ORDER BY 3 DESC LIMIT 8").fetchall())
    print("tipologie natura non lavori", con.execute(f"SELECT natura, tip, count(*) FROM '{OC}' WHERE natura <> '03' GROUP BY 1,2 ORDER BY 3 DESC LIMIT 25").fetchall())
    shutil.rmtree(T, ignore_errors=True)

if cosa == "halley":
    P = f"{B}/anac/tmp/halley.json"
    codici = json.load(open(f"{B}/prima_istat.json"))
    vecchio = json.load(open(P)) if os.path.exists(P) else {}
    senza = set(vecchio.get("senza", []))
    enti, righe, err = {}, [], 0
    pulisci = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()
    for i, c in enumerate(codici):
        if c in senza:
            continue
        if time.time() - T0 > 2700:
            print("tempo finito a", i); break
        for sto in ("", "1"):
            u = f"https://www.halleyweb.com/c{c}/mc/mc_p_ricerca.php?multiente=c{c}&sto={sto}"
            try:
                t = apri(u, 30).decode("utf-8", "replace")
            except Exception as ex:
                if getattr(ex, "code", 0) in (404, 403, 410) or "Not Found" in repr(ex):
                    senza.add(c)
                else:
                    err += 1
                break
            m = re.search(r'<table[^>]*id="table-albo".*?</table>', t, re.S)
            if not m:
                if not sto:
                    senza.add(c)
                break
            tt = re.search(r"<title>(.*?)</title>", t, re.S)
            enti[c] = pulisci(tt.group(1))[:80] if tt else c
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(0), re.S):
                cel = [pulisci(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
                if len(cel) >= 3:
                    righe.append({"c": c, "sto": sto, "cel": [x[:600] for x in cel]})
            time.sleep(1)
        if i % 50 == 0:
            print(i, len(enti), len(righe), len(senza), err, f"{time.time() - T0:.0f}s", flush=True)
    json.dump({"quando": time.strftime("%Y-%m-%d"), "enti": enti, "righe": righe, "senza": sorted(senza)}, open(P, "w"), ensure_ascii=False)
    print("halley: enti", len(enti), "righe", len(righe), "non halley", len(senza), "errori", err)
    for r in righe[:3] + righe[-2:]:
        print("  ", r)
