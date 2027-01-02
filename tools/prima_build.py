"""PRIMA DELL'INCARICO — opere di Abruzzo e Lazio per cui un incarico tecnico deve ancora essere dato.
Unisce tutte le fonti pubbliche che parlano PRIMA dell'affidamento diretto:
  1) elenchi dei contributi (Stato e Regioni), con o senza scadenza            -> tools/prima_fonti.json
  2) opere con codice (OpenCUP) senza incarico tecnico                          -> /tmp/opencup_prima.parquet (dal server)
  3) monitoraggio opere pubbliche BDAP-MOP (open data Ragioneria dello Stato)   -> finanziamenti per opera
  4) albi pretori (atti di indirizzo, DIP, nomina RUP, decisioni di contrarre)  -> albo.tinnvision.cloud
  5) richieste di preventivo e indagini aperte ora sulle piattaforme            -> indici/tecnici_live.json.gz, indici/piattaforme.json.gz
e toglie ciò che è già stato affidato guardando ANAC (storico dal server + avvisi giornalieri del repo).
Solo pagine e dati pubblici, come GaraPronta. Scrive indici/prima/<regione>.json.gz, g/prima/<regione>.html, docs/diag/prima_build.txt."""
import csv, glob, gzip, html, io, json, os, re, subprocess, sys, time, urllib.parse, urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

sys.path.insert(0, "pipeline"); sys.path.insert(0, "tools")
import duckdb
import inviti_live as IL
import settori as S

REG = {"abruzzo": "Abruzzo", "lazio": "Lazio"}
PROV = {"AQ": "abruzzo", "CH": "abruzzo", "PE": "abruzzo", "TE": "abruzzo", "RM": "lazio", "FR": "lazio", "LT": "lazio", "RI": "lazio", "VT": "lazio"}
TUTTE = "ABRUZZO|BASILICATA|CALABRIA|CAMPANIA|EMILIA[- ]ROMAGNA|FRIULI|LAZIO|LIGURIA|LOMBARDIA|MARCHE|MOLISE|PIEMONTE|PUGLIA|SARDEGNA|SICILIA|TOSCANA|TRENTINO|UMBRIA|VALLE D'AOSTA|VENETO"
OGGI = date.today()
UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) elenchi pubblici di opere e contributi"}
CUP = re.compile(r"\b[A-K]\d{2}[A-Z]\d{11}\b")
W = "/tmp/prima"; os.makedirs(W, exist_ok=True); os.makedirs("docs/diag", exist_ok=True); os.makedirs("indici/prima", exist_ok=True); os.makedirs("g/prima", exist_ok=True)
F = open("docs/diag/prima_build.txt", "w")
T0 = time.time()


def log(*a):
    s = " ".join(str(x) for x in a); print(f"[{time.time() - T0:4.0f}s]", s, flush=True); F.write(s + "\n"); F.flush()


def scarica(u, t=120):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t, context=IL.CTX)
    return r.geturl(), r.read()


def testo_pdf(p):
    return subprocess.run(["pdftotext", "-layout", p, "-"], capture_output=True, timeout=900).stdout.decode("utf-8", "replace")


euro = lambda v: f"{v:,.0f} €".replace(",", ".") if v else ""
e = html.escape

# ------------------------------------------------------------------ 1) ELENCHI DEI CONTRIBUTI
FONTI = json.load(open("tools/prima_fonti.json"))
OPERE = {}          # cup -> {"fonti": [id], "righe": {id: testo}, "reg_testo": ...}
STATO_FONTI = []
for f in FONTI:
    pdf = []
    pv = f"/tmp/fonti/{f['id']}.pdf"
    if os.path.exists(pv):
        pdf.append(pv)
    if not pdf:
        for u in f.get("url", []):
            if "dait.interno" in u:
                continue
            try:
                _, b = scarica(u)
                if b[:4] == b"%PDF":
                    p = f"{W}/{f['id']}.pdf"; open(p, "wb").write(b); pdf.append(p); break
            except Exception as ex:
                log("  ", f["id"], "non scaricato da", u[:70], repr(ex)[:80])
    if not pdf and f.get("pagina"):
        try:
            base, b = scarica(f["pagina"])
            t = b.decode("utf-8", "replace")
            link = []
            for h in re.findall(r"href=[\"']([^\"']+)[\"']", t):
                h = urllib.parse.urljoin(base, html.unescape(h))
                if re.search(r"\.pdf|/sites/default/files/|download", h, re.I) and h not in link:
                    link.append(h)
            for i, h in enumerate(link[:12]):
                try:
                    _, b = scarica(h)
                    if b[:4] == b"%PDF":
                        p = f"{W}/{f['id']}_{i}.pdf"; open(p, "wb").write(b); pdf.append(p)
                except Exception as ex:
                    pass
                time.sleep(1)
            if not pdf:
                log("  ", f["id"], "pagina letta ma nessun pdf tra", len(link), "link:", link[:6])
        except Exception as ex:
            log("  ", f["id"], "pagina non letta", repr(ex)[:100])
    n = 0
    ordine = []
    for p in pdf:
        try:
            t = testo_pdf(p)
        except Exception as ex:
            log("  ", f["id"], "pdf non leggibile", repr(ex)[:80]); continue
        righe = t.split("\n")
        for i, r in enumerate(righe):
            for m in CUP.finditer(r):
                c = m.group(0)
                if c not in ordine:
                    ordine.append(c)
                if f.get("primi") and ordine.index(c) >= f["primi"]:
                    continue
                ctx = " ".join(x.strip() for x in righe[max(0, i - 2): i + 3])
                prima = " ".join(righe[max(0, i - 6): i + 1])
                rg = re.findall(TUTTE, prima.upper())
                o = OPERE.setdefault(c, {"fonti": [], "righe": {}, "reg_testo": None})
                if f["id"] not in o["fonti"]:
                    o["fonti"].append(f["id"]); n += 1
                    o["righe"][f["id"]] = re.sub(r"\s+", " ", ctx)[:400]
                    o["reg_testo"] = o["reg_testo"] or (rg[-1].title() if rg else None)
    STATO_FONTI.append((f, len(pdf), n, len(ordine)))
    log(f"FONTE {f['id']}: file {len(pdf)} · codici opera nel documento {len(ordine)} · presi {n}" + (f" · prima posizione {ordine[0]}, quarta {ordine[3]}" if len(ordine) > 3 else ""))
log("opere dagli elenchi dei contributi (tutta Italia):", len(OPERE))

# ------------------------------------------------------------------ dati dal server: OpenCUP, ANAC servizi tecnici, gare di lavori
con = duckdb.connect()
haoc = os.path.exists("/tmp/opencup_prima.parquet")
OC = {}
if haoc:
    cols = [d[0] for d in con.execute("SELECT * FROM '/tmp/opencup_prima.parquet' LIMIT 0").description]
    log("OpenCUP colonne", cols)
    for r in con.execute("SELECT * FROM '/tmp/opencup_prima.parquet' WHERE upper(regione) IN ('ABRUZZO','LAZIO') OR cup IN (SELECT unnest(?))", [list(OPERE)]).fetchall():
        d = dict(zip(cols, r)); OC[d["cup"]] = d
    log("OpenCUP: opere di Abruzzo e Lazio (lavori, codice dal 2022) + quelle degli elenchi:", len(OC), "· ultimo codice", max((str(d["gen"]) for d in OC.values()), default="-"))
TEC = defaultdict(list)      # cup -> [(data, importo, oggetto, cig, fonte)]
if os.path.exists("/tmp/prima_tec.parquet"):
    for cup, cig, d, imp, ogg in con.execute("SELECT cup, cig, data, importo, ogg FROM '/tmp/prima_tec.parquet' WHERE cup IS NOT NULL").fetchall():
        TEC[cup].append((str(d), imp, ogg or "", cig, "ANAC"))
    log("ANAC storico: opere con almeno un incarico tecnico collegato", len(TEC), "· ultimo", con.execute("SELECT max(data) FROM '/tmp/prima_tec.parquet' WHERE cup IS NOT NULL AND data <= current_date").fetchone()[0])
LAV = {}
if os.path.exists("/tmp/cupcig.parquet"):
    try:
        LAV = {c: str(d) for c, d in con.execute("SELECT cup, lav_data FROM '/tmp/cupcig.parquet' WHERE lav_data IS NOT NULL").fetchall()}
    except Exception as ex:
        log("cupcig", repr(ex)[:100])
    log("opere con una gara di lavori già fatta", len(LAV))

# ------------------------------------------------------------------ ANAC giornaliero (repo): incarichi tecnici e gare, enti per regione
TECRE = re.compile(r"progett|pfte|fattibilit|direzione (?:dei )?lavori|\bd\.?\s?l\.?\b|coordinat\w+ (?:della |per la )?sicurezza|\bcs[pe]\b|collaud|geolog|rilie[vf]|verifica (?:del |della )?proget|supporto al rup|ingegneria|architettura|servizi\w* tecnic|incaric\w+ (?:professional|tecnic)|piano urbanistic|\bpuc\b|redazione", re.I)
ENTI = {"abruzzo": {}, "lazio": {}}
NOMI = {}
ng = 0
for f in sorted(glob.glob("data/*/*/*.json.gz")):
    m = re.search(r"data/(\d{4})/(\d\d)/(\d\d)", f)
    g = "-".join(m.groups())
    if g < "2026-01-01":
        continue
    for a in json.load(gzip.open(f, "rt")):
        if a.get("cf_ente"):
            NOMI[a["cf_ente"]] = a.get("ente") or ""
        for it in a.get("items") or []:
            try:
                rr = S.regioni_di(a, it) or []
            except Exception:
                rr = []
            for k, v in REG.items():
                if v in rr and a.get("cf_ente"):
                    ENTI[k][a["cf_ente"]] = a.get("ente") or ""
            cc = it.get("cup") or []
            cc = [cc] if isinstance(cc, str) else cc
            ds = it.get("descr") or a.get("titolo") or ""
            cc = set(cc) | set(CUP.findall(ds))
            if not cc:
                continue
            try:
                d = S.di(a, it)
            except Exception:
                d = None
            tecnico = bool(d and d[0] == S.TECNICI) or (bool(TECRE.search(ds)) and not (d and d[0] != S.TECNICI and re.search(r"\blavori\b", ds[:60], re.I)))
            lavori = bool(d and d[0] not in (S.TECNICI,)) and not tecnico
            for c in cc:
                if tecnico:
                    TEC[c].append((g, it.get("valore"), ds[:200], it.get("cig"), "ANAC " + ("affidato" if (a.get("tipologia") or "").startswith("AFFIDAMENTI") else "gara")))
                    ng += 1
                elif lavori and (it.get("valore") or 0) >= 40000 and re.search(r"lavori", ds, re.I):
                    LAV.setdefault(c, g)
log("ANAC giornaliero 2026: incarichi tecnici con codice opera", ng, "· enti Abruzzo", len(ENTI["abruzzo"]), "Lazio", len(ENTI["lazio"]))
# piattaforme: affidamenti tecnici con CUP (anche aggiudicati da poco, spesso prima di ANAC)
LIVE = json.load(gzip.open("indici/tecnici_live.json.gz", "rt"))["righe"] if os.path.exists("indici/tecnici_live.json.gz") else []
for x in LIVE:
    if x.get("cup"):
        m = re.match(r"(\d\d)/(\d\d)/(\d{4})", x.get("pub") or "")
        TEC[x["cup"]].append((f"{m[3]}-{m[2]}-{m[1]}" if m else "", None, x["t"], x.get("cig"), "piattaforma: " + x["stato"]))

TIPI = [("progettazione", r"progett|pfte|fattibilit|esecutiv"), ("direzione lavori", r"direzione (?:dei )?lavori|\bd\.?\s?l\.?\b|\bdll?\b"), ("sicurezza", r"sicurezza|\bcs[pe]\b"),
        ("geologia", r"geolog|geognost|indagin"), ("collaudo", r"collaud"), ("verifica del progetto", r"verifica"), ("supporto al RUP", r"supporto")]


def tipi(ogg):
    return [n for n, r in TIPI if re.search(r, ogg or "", re.I)]


# ------------------------------------------------------------------ 3) BDAP-MOP (tentativo: struttura dei dati aperti)
BDAP = {}
for k, cod in (("abruzzo", "13"), ("lazio", "12")):
    try:
        base, b = scarica(f"https://bdap-opendata.rgs.mef.gov.it/opendata/spd_mop_prg_mon_reg{cod}_01_9999", 60)
        t = b.decode("utf-8", "replace")
        link = sorted({urllib.parse.urljoin(base, html.unescape(h)) for h in re.findall(r"href=[\"']([^\"']+)[\"']", t) if re.search(r"csv|export|SpodCkan|download", h, re.I)})
        log("BDAP", k, "link ai dati:", link[:8])
        for h in link:
            if re.search(r"csv", h, re.I):
                _, b = scarica(h, 600)
                p = f"{W}/bdap_{k}.csv"; open(p, "wb").write(b)
                r = csv.reader(io.StringIO(b[:200000].decode("utf-8", "replace")), delimiter=";" if b[:3000].count(b";") > b[:3000].count(b",") else ",")
                hd = next(r); log("BDAP", k, "byte", len(b), "colonne", hd); log("BDAP esempio", next(r)[:48])
                BDAP[k] = p
                break
    except Exception as ex:
        log("BDAP", k, "non letto:", repr(ex)[:140])

# ------------------------------------------------------------------ 4) ALBI PRETORI (tinnvision): segnali degli ultimi 60 giorni
SEG = re.compile(r"(?:atto|linee|indirizz\w+) (?:di indirizzo )?.{0,60}(?:incaric|affidament|redazione|progett)|documento di indirizzo alla progett|\bD\.I\.P\.|\(DIP\)|nomina.{0,25}(?:R\.?U\.?P\.?\b|responsabile unic)|(?:determina\w*|decisione) (?:a|di) contrarre|richiesta (?:di )?preventiv|indagine di mercato|manifestazion\w+ di interesse|avviso (?:pubblico )?esplorativ|presa d.atto.{0,40}finanziament|concessione.{0,30}contribut|assegnazione.{0,30}contribut|accertamento.{0,20}entrata|approvazione.{0,30}(?:pfte|progetto di fattibilit|quadro economico)|variazione.{0,40}programma triennale", re.I)
OPERA = re.compile(r"progett|lavori|messa in sicurezza|riqualificaz|manutenzione straordinaria|adeguament|dissesto|sismic|ristrutturaz|realizzazione|costruzione|piano urbanistic|\bpuc\b|\bptu\b|efficientamento|strad|scuol|edifici|impiant\w+ sportiv|cimiter|ingegneria|architettura|geolog|collaud|direzione lavori|tecnic", re.I)
VIA = re.compile(r"liquidaz|pagament|saldo|\bSAL\b|stato final|acconto|rimbors|graduatoria|elettoral|assunzion|concorso|personale|dipendent|mensa|trasporto scolastico|sgombero neve|pulizia|assicurativ|legale|avvocat|software|buoni pasto|carburant|cancelleria|eventi|manifestazioni natalizie|contributo (?:economico|a favore)|associazion|concessione (?:loculo|suolo|in uso)", re.I)
FATTO = re.compile(r"affidamento (?:diretto )?(?:all[ao’']|alla ditta|allo studio|al dott|all.ing|all.arch|al geom)|aggiudicazione|affidat[oa] a\b|impegno di spesa in favore", re.I)
ALBO = defaultdict(list)
noti = set()
if os.path.exists("indici/albo_prova.json.gz"):
    noti = set(json.load(gzip.open("indici/albo_prova.json.gz", "rt")).get("atti", {}))
DA = (OGGI - timedelta(days=60)).isoformat()


def ddmm(s):
    m = re.match(r"(\d\d)/(\d\d)/(\d{4})", s or ""); return f"{m[3]}-{m[2]}-{m[1]}" if m else ""


prova = [(k, cf) for k in ENTI for cf in ENTI[k] if k == "lazio" or cf in noti or not noti]
log("albi: enti da interrogare", len(prova))
na = 0
for i, (k, cf) in enumerate(prova):
    if time.time() - T0 > 3000:
        log("albi: tempo finito a", i); break
    try:
        _, b = scarica(f"https://albo.tinnvision.cloud/export/csv?wich=all&da={DA}&a={OGGI}&ente={cf}", 40)
    except Exception:
        time.sleep(.5); continue
    t = b.decode("utf-8", "replace")
    if len(t) > 200 and not t.lstrip().startswith("<"):
        na += 1
        for r in list(csv.reader(io.StringIO(t), delimiter=";"))[1:]:
            if len(r) >= 9 and SEG.search(r[8]) and OPERA.search(r[8]) and not VIA.search(r[8]):
                ALBO[k].append({"cf": cf, "ente": ENTI[k][cf], "pub": ddmm(r[3]), "tipo": r[2].strip().title()[:40], "ogg": re.sub(r"\s+", " ", r[8]).replace("\ufffd", "'")[:420], "cup": CUP.findall(r[8].upper()),
                                "fatto": bool(FATTO.search(r[8])), "link": f"https://albo.tinnvision.cloud/archivio?ente={cf}"})
    time.sleep(.5)
log("albi con dati", na, "· segnali Abruzzo", len(ALBO["abruzzo"]), "Lazio", len(ALBO["lazio"]))

# ------------------------------------------------------------------ 5) APERTE ORA sulle piattaforme
HREG = {}
try:
    for h, d in IL.host_da_avvisi().items():
        if d["reg"]:
            HREG[h] = max(d["reg"], key=d["reg"].get)
except Exception as ex:
    log("host", repr(ex)[:100])
APERTE = defaultdict(list)


def fut(s):
    try:
        return datetime.strptime(s[:16], "%d/%m/%Y %H:%M") > datetime.utcnow() + timedelta(hours=1)
    except Exception:
        return False


for x in LIVE:
    k = next((k for k, v in REG.items() if HREG.get(x["h"]) == v), None)
    if k and fut(x.get("scad") or ""):
        APERTE[k].append({"ente": x["ente"], "t": re.sub(r"^Tecnici ", "", x["t"]), "v": x["v"], "scad": x["scad"], "proc": x["proc"], "u": f"https://{x['h']}/gare/dettaglio.php?codice={x['cod']}"})
log("richieste tecniche aperte ora: Abruzzo", len(APERTE["abruzzo"]), "Lazio", len(APERTE["lazio"]))

# ------------------------------------------------------------------ UNIONE
FN = {f["id"]: f for f in FONTI}


def regione_di(c):
    d = OC.get(c)
    if d and d.get("regione"):
        r = d["regione"].strip().lower()
        if r in REG:
            return r
        return None
    o = OPERE.get(c)
    return (o["reg_testo"] or "").lower() if o and (o["reg_testo"] or "").lower() in REG else None


def scheda(c):
    d, o = OC.get(c) or {}, OPERE.get(c) or {"fonti": [], "righe": {}}
    inc = sorted({(x[0], x[3] or x[2][:40]): x for x in TEC.get(c, [])}.values())
    fatti = sorted({t for x in inc for t in tipi(x[2])})
    riga = next(iter(o["righe"].values()), "")
    return {"cup": c, "ente": NOMI.get(d.get("cf") or "", "") or "", "cf": d.get("cf"), "prov": [p for p in (d.get("prov") or []) if p], "titolo": re.sub(r"\s+", " ", (d.get("descr") or riga or "")).strip()[:260],
            "costo": d.get("costo"), "codice_dal": str(d.get("gen") or "")[:10], "fonti": o["fonti"], "riga": riga,
            "incarichi": [{"data": x[0], "importo": x[1], "ogg": x[2][:160], "cig": x[3], "da": x[4]} for x in inc][:12], "gia": fatti, "lavori": LAV.get(c),
            "albo": []}


OUT = {}
for k in REG:
    S1 = [scheda(c) for c in OPERE if regione_di(c) == k]
    # opere con codice recente, senza alcun incarico tecnico e senza gara di lavori, non già negli elenchi
    S2 = []
    for c, d in OC.items():
        if c in OPERE or (d.get("regione") or "").strip().lower() != k:
            continue
        if str(d.get("gen") or "") < (OGGI - timedelta(days=540)).isoformat() or (d.get("costo") or 0) < 100000 or (d.get("costo") or 0) > 20000000:
            continue
        if TEC.get(c) or LAV.get(c) or d.get("chiusa") or (d.get("tip") or "") == "MANUTENZIONE ORDINARIA":
            continue
        S2.append(scheda(c))
    per = defaultdict(list)
    for a in ALBO[k]:
        for c in a["cup"]:
            per[c].append(a)
    for s in S1 + S2:
        s["albo"] = per.get(s["cup"], [])
    OUT[k] = {"aggiornato": datetime.now().isoformat(timespec="minutes"), "contributi": S1, "codice": sorted(S2, key=lambda s: s["codice_dal"], reverse=True),
              "albo": sorted(ALBO[k], key=lambda a: a["pub"], reverse=True), "aperte": sorted(APERTE[k], key=lambda x: datetime.strptime(x["scad"][:16], "%d/%m/%Y %H:%M"))}
    json.dump(OUT[k], gzip.open(f"indici/prima/{k}.json.gz", "wt"), ensure_ascii=False, default=str)
    senza = [s for s in S1 if not s["incarichi"]]
    sprog = [s for s in S1 if "progettazione" not in s["gia"]]
    log(f"\n=== {REG[k].upper()} · opere negli elenchi dei contributi {len(S1)} · senza alcun incarico tecnico visto {len(senza)} · senza progettazione vista {len(sprog)} · con gara lavori già fatta {sum(bool(s['lavori']) for s in S1)}")
    for fid, n in Counter(x for s in S1 for x in s["fonti"]).most_common():
        ss = [s for s in S1 if fid in s["fonti"]]
        log(f"   {fid}: {n} opere · senza incarico tecnico {sum(not s['incarichi'] for s in ss)} · senza progettazione {sum('progettazione' not in s['gia'] for s in ss)} · senza nome ente {sum(not s['ente'] for s in ss)}")
    log(f"   opere con codice recente senza incarico né gara (non negli elenchi): {len(S2)} · segnali albo {len(ALBO[k])} (di cui non ancora affidati {sum(not a['fatto'] for a in ALBO[k])}) · aperte ora {len(APERTE[k])}")
    for s in senza[:12]:
        log("     ·", s["cup"], s["ente"][:30], "|", s["titolo"][:80], "|", euro(s["costo"]), "|", s["fonti"])

# ------------------------------------------------------------------ PAGINE
CSS = """body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#f5f5f7;color:#1d1d1f;line-height:1.45}main{max-width:760px;margin:0 auto;padding:16px}
h1{font-size:24px;margin:8px 0}h2{font-size:18px;margin:26px 0 6px}p.s{color:#6e6e73;font-size:14px;margin:4px 0 12px}.c{background:#fff;border-radius:14px;padding:14px 16px;margin:10px 0;box-shadow:0 1px 2px rgba(0,0,0,.05)}
.e{font-size:12px;color:#6e6e73;text-transform:uppercase;letter-spacing:.04em}.t{font-weight:600;margin:3px 0 6px}.r{font-size:14px;color:#3a3a3c;margin:3px 0}.b{display:inline-block;font-size:12px;border-radius:20px;padding:2px 9px;margin:2px 4px 2px 0}
.ro{background:#ffe5e3;color:#b3261e}.gi{background:#fff4d6;color:#8a5a00}.ve{background:#e3f6e8;color:#1b6e34}.gr{background:#eeeef0;color:#48484a}a{color:#007aff;text-decoration:none}
details{background:#fff;border-radius:14px;margin:10px 0;padding:4px 16px}summary{padding:10px 0;font-weight:600;cursor:pointer}.k{display:flex;gap:8px;flex-wrap:wrap}.k div{background:#fff;border-radius:12px;padding:10px 14px;flex:1;min-width:120px}.k b{font-size:22px;display:block}"""


def carta(s, fonte=True):
    mancano = [t for t in ("progettazione", "direzione lavori", "collaudo") if t not in s["gia"]]
    h = f'<div class="c"><div class="e">{e(s["ente"] or "ente da verificare")}{" · " + e(", ".join(s["prov"])) if s["prov"] else ""}</div><div class="t">{e(s["titolo"] or s["cup"])}</div>'
    if s["costo"]:
        h += f'<div class="r">Costo dell\'opera: <b>{euro(s["costo"])}</b></div>'
    if fonte:
        for fid in s["fonti"]:
            f = FN[fid]
            h += f'<div class="r">Fonte: {e(f["nome"])}' + (f' — <b>{e(f["scadenza"])}</b>' if f.get("scadenza") else "") + "</div>"
    if not s["incarichi"]:
        h += '<span class="b ro">nessun incarico tecnico risulta ancora</span>'
    else:
        h += "".join(f'<span class="b ve">già dato: {e(t)}</span>' for t in s["gia"]) + "".join(f'<span class="b gi">non risulta: {e(t)}</span>' for t in mancano)
        u = s["incarichi"][-1]
        h += f'<div class="r">Ultimo incarico visto: {e(u["data"])}{" · " + euro(u["importo"]) if u["importo"] else ""} · {e(u["ogg"][:110])}</div>'
    if s["lavori"]:
        h += f'<span class="b gr">gara dei lavori già vista ({e(str(s["lavori"])[:10])})</span>'
    for a in s["albo"][:2]:
        h += f'<div class="r">Albo pretorio {e(a["pub"])}: {e(a["ogg"][:160])}</div>'
    return h + f'<div class="r" style="color:#8e8e93;font-size:12px">Codice opera {s["cup"]}</div></div>'


for k, o in OUT.items():
    S1 = o["contributi"]
    urg = [s for s in S1 if any(FN[f].get("scad_data") for f in s["fonti"]) and "progettazione" not in s["gia"]]
    altri = [s for s in S1 if s not in urg and not s["incarichi"] and not s["lavori"]]
    parz = [s for s in S1 if s not in urg and s["incarichi"] and not s["lavori"] and any(t not in s["gia"] for t in ("progettazione", "direzione lavori"))]
    alb = [a for a in o["albo"] if not a["fatto"]]
    H = f'<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>Prima dell\'incarico · {REG[k]} · GaraPronta</title><style>{CSS}</style><main>'
    H += f'<h1>Prima dell\'incarico · {REG[k]}</h1><p class="s">Opere per cui un incarico tecnico deve ancora essere dato. Aggiornato il {OGGI.strftime("%d/%m/%Y")}. È un elenco di segnali pubblici: l\'ente può anche progettare con i propri uffici.</p>'
    H += f'<div class="k"><div><b>{len(urg)}</b>con scadenza, progettazione non ancora vista</div><div><b>{len(o["aperte"])}</b>richieste aperte adesso</div><div><b>{len(alb)}</b>atti degli albi pretori</div><div><b>{len(altri) + len(parz)}</b>opere finanziate senza incarico completo</div><div><b>{len(o["codice"])}</b>opere con codice nuovo</div></div>'
    H += '<h2>1 · Con scadenza: progettazione da affidare</h2><p class="s">Il contributo si perde se il contratto non è firmato entro la data.</p>' + ("".join(carta(s) for s in sorted(urg, key=lambda s: (bool(s["incarichi"]), s["ente"]))) or '<p class="s">Nessuna.</p>')
    H += '<h2>2 · Aperte adesso sulle piattaforme</h2><p class="s">Richieste di preventivo, indagini e gare di servizi tecnici con scadenza futura. In alcune può rispondere solo chi è invitato.</p>'
    H += "".join(f'<div class="c"><div class="e">{e(x["ente"])}</div><div class="t"><a href="{e(x["u"])}">{e(x["t"][:220])}</a></div><div class="r">{e(x["proc"] or "")} · € {e(x["v"])} · scade il <b>{e(x["scad"])}</b></div></div>' for x in o["aperte"]) or '<p class="s">Nessuna in questo momento.</p>'
    H += '<h2>3 · Atti degli albi pretori (ultimi 60 giorni)</h2><p class="s">Atti di indirizzo, documenti di indirizzo alla progettazione, nomine del responsabile, decisioni di contrarre, finanziamenti ottenuti. Sono letti gli enti che usano l\'albo Tinn.</p>'
    H += "".join(f'<div class="c"><div class="e">{e(a["ente"])} · {e(a["pub"])} · {e(a["tipo"])}</div><div class="r">{e(a["ogg"])}</div><div class="r"><a href="{e(a["link"])}">Apri l\'albo dell\'ente</a></div></div>' for a in alb[:80]) or '<p class="s">Nessuno.</p>'
    H += f'<h2>4 · Opere finanziate: incarichi ancora da dare</h2><details><summary>Senza nessun incarico tecnico ({len(altri)})</summary>' + "".join(carta(s) for s in sorted(altri, key=lambda s: s["ente"])[:300]) + "</details>"
    H += f'<details><summary>Con incarichi solo in parte ({len(parz)})</summary>' + "".join(carta(s) for s in sorted(parz, key=lambda s: s["ente"])[:300]) + "</details>"
    H += f'<h2>5 · Opere con codice nuovo</h2><p class="s">Opere registrate negli ultimi 18 mesi (da 100 mila euro in su) senza incarico tecnico né gara di lavori. Segnale più debole: in passato circa 1 su 6 è diventata incarico entro un anno.</p><details><summary>Elenco ({len(o["codice"])})</summary>' + "".join(carta(s, False) for s in o["codice"][:400]) + "</details>"
    H += '<h2>Da dove vengono i dati</h2><div class="c">' + "".join(f'<div class="r">{"✓" if n else "✗"} {e(f["nome"])}: {n} opere lette in tutta Italia{"" if nf else " (documento non raggiunto)"}</div>' for f, nf, n, _ in STATO_FONTI) + '<div class="r">✓ OpenCUP (opere con codice), ANAC (incarichi già dati), albi pretori Tinn, piattaforme TuttoGare/ASMECOMM</div></div></main></html>'
    open(f"g/prima/{k}.html", "w").write(H)
    log(f"pagina {k}: con scadenza {len(urg)} · aperte {len(o['aperte'])} · albo {len(alb)} · senza incarico {len(altri)} · in parte {len(parz)} · codice nuovo {len(o['codice'])}")
log("fine")
