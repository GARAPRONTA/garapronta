"""Albi pretori: l'incarico tecnico si vede PRIMA (delibera di indirizzo, DIP, nomina RUP, determina a contrarre)?
1) per gli enti abruzzesi: quale programma usano per l'albo (dalla home del sito ufficiale);
2) per quelli su albo.tinnvision.cloud: scarico ufficiale in CSV degli ultimi 6 mesi e confronto con gli affidamenti usciti su ANAC.
Solo pagine pubbliche, come GaraPronta, una richiesta al secondo. Scrive docs/diag/albo.txt e indici/albo_prova.json.gz."""
import glob, gzip, html, io, json, os, re, sys, time, urllib.parse, urllib.request, csv
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

sys.path.insert(0, "pipeline"); sys.path.insert(0, "tools")
import inviti_live as IL
import settori as S
os.makedirs("docs/diag", exist_ok=True)
F = open("docs/diag/albo.txt", "w")


def log(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); F.write(s + "\n"); F.flush()


def apri(u, t=25):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) atti pubblici albo pretorio"}), timeout=t, context=IL.CTX)
    return r.geturl(), r.read().decode("utf-8", "replace")


ANAC, ENTI = [], {}
for f in sorted(glob.glob("data/*/*/*.json.gz"))[-160:]:
    g = "-".join(re.search(r"data/(\d{4})/(\d\d)/(\d\d)", f).groups())
    for a in json.load(gzip.open(f, "rt")):
        if a.get("tipo") != "avviso":
            continue
        for it in a.get("items") or []:
            if "Abruzzo" not in (S.regioni_di(a, it) or []):
                continue
            if a.get("cf_ente"):
                ENTI[a["cf_ente"]] = a["ente"]
            d = S.di(a, it)
            if (a.get("tipologia") or "").startswith("AFFIDAMENTI_DIR") and d and d[0] == S.TECNICI:
                ANAC.append({"g": g, "ente": a["ente"], "cf": a.get("cf_ente"), "cig": it.get("cig"), "v": it.get("valore"), "t": it.get("descr") or a.get("titolo") or ""})
k = lambda s: re.sub(r"[^A-Z]", "", re.sub(r"\(.*?\)|PROVINCIA.*$", "", (s or "").upper()))
nome2cf = {k(v): c for c, v in ENTI.items()}
for x in ANAC:
    x["cf"] = x["cf"] or nome2cf.get(k(x["ente"]))
log("enti abruzzesi con codice fiscale", len(ENTI), "· affidamenti tecnici", len(ANAC), "· con ente riconosciuto", sum(bool(x["cf"]) for x in ANAC))

# --- 1) che albo usano
siti = json.load(gzip.open("indici/ipa_siti.json.gz", "rt"))


def sito(cf):
    x = siti.get(cf) if isinstance(siti, dict) else None
    x = x.get("sito") or x.get("s") or x.get("u") if isinstance(x, dict) else (x[0] if isinstance(x, list) and x else x)
    return x if not x or str(x).startswith("http") else "https://" + str(x)


def albo(cf):
    u = sito(cf)
    if not u:
        return cf, None, "senza sito"
    try:
        base, t = apri(u, 20)
    except Exception as ex:
        return cf, None, "errore " + type(ex).__name__
    L = [urllib.parse.urljoin(base, html.unescape(h)) for h, n in re.findall(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", t, re.S | re.I) if re.search(r"albo", h + re.sub("<[^>]+>", " ", n), re.I)]
    return cf, L[:4], None


with ThreadPoolExecutor(8) as ex:
    AL = list(ex.map(albo, ENTI))
dom = lambda u: ".".join(urllib.parse.urlparse(u).netloc.split(".")[-2:])
C = Counter()
ENTE_ALBO = {}
for cf, L, e in AL:
    est = [u for u in L or [] if dom(u) != dom(sito(cf) or "")]
    u = (est or L or [None])[0]
    ENTE_ALBO[cf] = u
    C[dom(u) if est else ("stesso sito" if u else (e or "non trovato"))] += 1
log("albo per programma:", C.most_common(25))

# --- 2) tinnvision
A = defaultdict(list)
n = 0
for cf in ENTI:
    u = f"https://albo.tinnvision.cloud/export/csv?wich=all&da=2026-07-01&a={date.today()}&ente={cf}"
    try:
        _, t = apri(u, 40)
    except Exception as ex:
        if n < 3:
            log("tinnvision", cf, ENTI[cf], repr(ex)[:120])
        n += 1; time.sleep(.6); continue
    if len(t) > 300 and not t.lstrip().startswith("<"):
        if not A:
            log("esempio CSV:", repr(t[:900]))
        r = list(csv.reader(io.StringIO(t), delimiter=";" if t[:400].count(";") > t[:400].count(",") else ","))
        A[cf] = [x for x in r if x]
    time.sleep(.6)
log("enti con albo tinnvision", len(A), [(ENTI[c], len(v)) for c, v in A.items()][:60], "errori", n)
json.dump({"enti": ENTI, "albo": ENTE_ALBO, "atti": A, "anac": ANAC}, gzip.open("indici/albo_prova.json.gz", "wt"), ensure_ascii=False)
log("fine")
