"""Albi pretori di Abruzzo e Lazio (enti con albo Tinn): atti degli ultimi 60 giorni che annunciano un incarico tecnico.
Scrive indici/prima/albo.json.gz. Solo lo scarico pubblico in CSV previsto dal sito, una richiesta ogni mezzo secondo."""
import csv, glob, gzip, io, json, os, re, sys, time, urllib.request
from collections import defaultdict
from datetime import date, timedelta
sys.path.insert(0, "pipeline"); sys.path.insert(0, "tools")
import inviti_live as IL
import settori as S
csv.field_size_limit(10**8)
REG = {"abruzzo": "Abruzzo", "lazio": "Lazio"}
OGGI = date.today(); T0 = time.time()
UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) atti pubblici albo pretorio"}
CUP = re.compile(r"\b[A-K]\d{2}[A-Z]\d{11}\b")
os.makedirs("indici/prima", exist_ok=True)


def scarica(u, t=40):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t, context=IL.CTX); return r.geturl(), r.read()


ENTI = {"abruzzo": {}, "lazio": {}}
visti = set()
lim = (OGGI - timedelta(days=200)).isoformat()
for f in sorted(glob.glob("data/*/*/*.json.gz")):
    m = re.search(r"data/(\d{4})/(\d\d)/(\d\d)", f)
    if "-".join(m.groups()) < lim:
        continue
    for a in json.load(gzip.open(f, "rt")):
        cf = a.get("cf_ente")
        if not cf or cf in visti or not a.get("items"):
            continue
        visti.add(cf)
        try:
            rr = S.regioni_di(a, a["items"][0]) or []
        except Exception:
            rr = []
        for k, v in REG.items():
            if v in rr:
                ENTI[k][cf] = a.get("ente") or ""
print("enti", {k: len(v) for k, v in ENTI.items()}, f"{time.time() - T0:.0f}s", flush=True)
# ------------------------------------------------------------------ 4) ALBI PRETORI (tinnvision): segnali degli ultimi 60 giorni
SEG = re.compile(r"(?:atto|linee|indirizz\w+) (?:di indirizzo )?.{0,60}(?:incaric|affidament|redazione|progett)|documento di indirizzo alla progett|\bD\.I\.P\.|\(DIP\)|nomina.{0,25}(?:R\.?U\.?P\.?\b|responsabile unic)|(?:determina\w*|decisione) (?:a|di) contrarre|richiesta (?:di )?preventiv|indagine di mercato|manifestazion\w+ di interesse|avviso (?:pubblico )?esplorativ|presa d.atto.{0,40}finanziament|concessione.{0,30}contribut|assegnazione.{0,30}contribut|accertamento.{0,20}entrata|approvazione.{0,30}(?:pfte|progetto di fattibilit|quadro economico)|variazione.{0,40}programma triennale", re.I)
OPERA = re.compile(r"progett|lavori|messa in sicurezza|riqualificaz|manutenzione straordinaria|adeguament|dissesto|sismic|ristrutturaz|realizzazione|costruzione|piano urbanistic|\bpuc\b|\bptu\b|efficientamento|strad|scuol|edifici|impiant\w+ sportiv|cimiter|ingegneria|architettura|geolog|collaud|direzione lavori|tecnic", re.I)
VIA = re.compile(r"liquidaz|pagament|saldo|\bSAL\b|stato final|acconto|rimbors|graduatoria|elettoral|assunzion|concorso|personale|dipendent|mensa|trasporto scolastico|sgombero neve|pulizia|assicurativ|legale|avvocat|software|buoni pasto|carburant|cancelleria|eventi|manifestazioni natalizie|contributo (?:economico|a favore)|associazion|concessione (?:loculo|suolo|in uso)", re.I)
FATTO = re.compile(r"affidamento (?:diretto )?(?:all[ao’']|alla ditta|allo studio|al dott|all.ing|all.arch|al geom)|aggiudicazione|affidat[oa] a\b|impegno di spesa in favore", re.I)
ALBO = defaultdict(list)
vecchio = json.load(gzip.open("indici/prima/albo.json.gz", "rt")) if os.path.exists("indici/prima/albo.json.gz") else {}
SENZA = set(vecchio.get("senza_albo_tinn", []))      # enti già provati che non usano questo albo: non si richiedono ogni giorno
CON = []
DA = (OGGI - timedelta(days=60)).isoformat()


def ddmm(s):
    m = re.match(r"(\d\d)/(\d\d)/(\d{4})", s or ""); return f"{m[3]}-{m[2]}-{m[1]}" if m else ""


prova = [(k, cf) for k in ENTI for cf in ENTI[k] if cf not in SENZA]
print("albi: enti da interrogare", len(prova))
na = 0
for i, (k, cf) in enumerate(prova):
    if time.time() - T0 > 2400:
        print("albi: tempo finito a", i); break
    try:
        _, b = scarica(f"https://albo.tinnvision.cloud/export/csv?wich=all&da={DA}&a={OGGI}&ente={cf}", 40)
    except Exception:
        time.sleep(.5); continue
    t = b.decode("utf-8", "replace")
    if t.lstrip().startswith("<") or len(t) < 120:
        SENZA.add(cf)
    if len(t) > 200 and not t.lstrip().startswith("<"):
        na += 1; CON.append(cf)
        for r in list(csv.reader(io.StringIO(t), delimiter=";"))[1:]:
            if len(r) >= 9 and SEG.search(r[8]) and OPERA.search(r[8]) and not VIA.search(r[8]):
                ALBO[k].append({"cf": cf, "ente": ENTI[k][cf], "pub": ddmm(r[3]), "tipo": r[2].strip().title()[:40], "ogg": re.sub(r"\s+", " ", r[8]).replace("\ufffd", "'")[:420], "cup": CUP.findall(r[8].upper()),
                                "fatto": bool(FATTO.search(r[8])), "link": f"https://albo.tinnvision.cloud/archivio?ente={cf}"})
    time.sleep(.5)
print("albi con dati", na, "· segnali Abruzzo", len(ALBO["abruzzo"]), "Lazio", len(ALBO["lazio"]))

# ---- albi Halley letti dal server italiano
HP = {"066": "abruzzo", "067": "abruzzo", "068": "abruzzo", "069": "abruzzo", "056": "lazio", "057": "lazio", "058": "lazio", "059": "lazio", "060": "lazio"}
nh = 0
if os.path.exists("/tmp/halley.json"):
    hj = json.load(open("/tmp/halley.json")); visti = set()
    for r in hj.get("righe", []):
        cel = r["cel"]; ogg = max(cel, key=len); tutto = " ".join(cel)
        dd = [ddmm(x) for x in re.findall(r"\d\d/\d\d/\d{4}", tutto)]
        dd = [x for x in dd if x and x <= str(OGGI)]
        pub = max(dd) if dd else ""
        k = HP.get(r["c"][:3])
        if not k or (r["c"], ogg) in visti or (pub and pub < DA):
            continue
        visti.add((r["c"], ogg))
        if SEG.search(ogg) and OPERA.search(ogg) and not VIA.search(ogg):
            nh += 1
            tipo = next((x for x in cel if x != ogg and re.fullmatch(r"[A-ZÀ' .]{4,40}", x)), "")
            ALBO[k].append({"cf": "halley:" + r["c"], "ente": re.sub(r"\s*[-|].*$", "", hj["enti"].get(r["c"], "")).strip() or r["c"], "pub": pub, "tipo": tipo.title(), "ogg": ogg[:420], "cup": CUP.findall(ogg.upper()),
                            "fatto": bool(FATTO.search(ogg)), "link": f"https://www.halleyweb.com/c{r['c']}/mc/mc_p_ricerca.php"})
    print("halley: enti", len(hj.get("enti", {})), "righe", len(hj.get("righe", [])), "segnali", nh)
json.dump({"aggiornato": str(OGGI), "segnali": ALBO, "halley_enti": nh, "enti_con_albo": CON, "senza_albo_tinn": sorted(SENZA)}, gzip.open("indici/prima/albo.json.gz", "wt"), ensure_ascii=False)
