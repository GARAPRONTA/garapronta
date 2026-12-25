"""Avvisi piccoli pubblicati solo sui siti degli enti (indagini di mercato, manifestazioni di interesse, richieste di preventivo, elenchi).
Per ogni ente delle regioni in REGIONI: pagina iniziale -> pagine "avvisi / bandi di gara" dello stesso sito -> titoli degli avvisi.
Regole: si presenta come GaraPronta, rispetta robots.txt, una richiesta al secondo per sito, solo pagine pubbliche;
se un sito rifiuta (401/403/429) o chiede una verifica ci si ferma lì e si annota. Mai piattaforme che hanno detto no (VIETATI).
Uso: python tools/siti_enti.py [quanti]   Scrive indici/siti_enti.json.gz"""
import collections, concurrent.futures as cf, datetime as dt, gzip, html, json, os, re, ssl, sys, time, urllib.error, urllib.parse as up, urllib.request, urllib.robotparser
sys.path[:0] = ["pipeline"]
REGIONI = [x.strip() for x in os.environ.get("REGIONI", "Abruzzo,Lazio").split(",")]
UA = "GaraPronta/1.0 (+https://garapronta.github.io/garapronta/; garapronta@gmail.com)"
FILE = "indici/siti_enti.json.gz"
VIETATI = re.compile(r"acquistitelematici|traspare\.com|PortaleAppalti|maggiolicloud|gruppoacea|acea\.it|stradeanas|acquistinretepa|facebook|twitter|instagram|youtube|whatsapp|t\.me/|linkedin|google\.", re.I)
CTX = ssl.create_default_context()
try:
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
    CTX.load_verify_locations("tools/ca/sectigo_r36_r46.pem")
except Exception:
    pass

# pagine da aprire (testo del collegamento o indirizzo), in ordine di utilità
PAGINE = [(9, re.compile(r"manifestazion\w* (?:di |d.)interesse|indagin\w* di mercato|avvisi (?:di gara|e gare)|gare (?:e|d.) ?appalt|bandi di gara(?! e contratti)|elenc\w+ (?:operatori|professionist)", re.I)),
          (8, re.compile(r"bandi di gara e contratti|bandi[-_ ]di[-_ ]gara|bandi[-_ ]gara|gare[-_ ]e[-_ ]contratti|bandi e avvisi|avvisi e bandi|bandi, gare", re.I)),
          (7, re.compile(r"^\s*(?:tutti gli )?avvisi\s*$|/novita/avvisi|/avvisi/?$|/category/avvisi|tipologia_notizia/avvisi|^\s*bandi\s*$|^\s*gare\s*$|vedi tutti gli avvisi", re.I)),
          (4, re.compile(r"amministrazione[-_ ]trasparente|^\s*novit[àa]\s*$|/novita/?$|^\s*notizie\s*$|tutte le (?:novit|notizie)", re.I))]
AVVISO = re.compile(r"manifestazion\w* (?:di |d.)\s?interesse|indagin\w* (?:esplorativ\w* )?di mercato|avviso (?:pubblico )?(?:esplorativ|di indagine|di consultazion|per (?:la )?(?:ricerca|acquisizione|richiesta) (?:di )?(?:preventiv|offert))|"
                    r"richiest\w* (?:di )?(?:preventiv|offert)|procedura (?:negoziata|aperta)|(?:elenc\w+|albo|short ?list) .{0,40}(?:professionist|operator|avvocat|ditte|impres|fornitor|tecnic)|"
                    r"(?:avviso|bando|gara|appalto|affidamento) .{0,60}(?:incaric|lavori|servizi\w? (?:di|tecnic)|progettazion|manutenzion|collaud|direzione)|concorso di (?:progettazione|idee)", re.I)
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()


class Stop(Exception):
    pass


class Sito:
    def __init__(s, u):
        p = up.urlparse(u if "//" in u else "https://" + u)
        s.base, s.host, s.n, s.t, s.rob, s.note = f"{p.scheme or 'https'}://{p.netloc}/", p.netloc.lower(), 0, 0, None, []

    def grezzo(s, u):
        time.sleep(max(0, 1.1 - (time.time() - s.t))); s.t = time.time(); s.n += 1
        r = urllib.request.urlopen(urllib.request.Request(up.quote(u, safe=":/?&=%#+,;@~!$'()*[]"), headers={"User-Agent": UA, "Accept": "text/html,*/*;q=0.5", "Accept-Language": "it"}), timeout=25, context=CTX)
        return r, r.read(3_000_000)

    def robots(s):
        s.rob = urllib.robotparser.RobotFileParser()
        try:
            r, b = s.grezzo(s.base + "robots.txt")
            t = b.decode("utf-8", "replace")
            s.rob.parse(t.splitlines() if "html" not in (r.headers.get("content-type") or "") else [])
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                raise Stop(f"robots {e.code}")
            s.rob.parse([])
        except Exception:
            s.rob.parse([])

    def pagina(s, u):
        if s.rob is None:
            s.robots()
        if VIETATI.search(u) or not s.rob.can_fetch("GaraPronta", u):
            s.note.append("non consentita: " + u[:90]); return None, ""
        try:
            r, b = s.grezzo(u)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                raise Stop(f"rifiuta ({e.code})")
            s.note.append(f"{e.code} {u[:90]}"); return None, ""
        if "html" not in (r.headers.get("content-type") or "html"):
            return None, ""
        m = re.search(rb"charset=[\"']?([\w-]+)", b[:3000]) or re.search(rb"charset=([\w-]+)", (r.headers.get("content-type") or "").encode())
        t = b.decode(m[1].decode() if m else "utf-8", "replace") if not m or m[1].lower() != b"none" else b.decode("utf-8", "replace")
        if re.search(r"not a robot|non sei un robot|cf-challenge|Just a moment\.\.\.|captcha-delivery|Request unsuccessful", t[:20000], re.I) and len(t) < 40000:
            raise Stop("chiede una verifica")
        return r.geturl(), t


def netto(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style|svg)[^>]*>.*?</\1>", " ", x)))).strip()


def collegamenti(u, t):
    t = re.sub(r"(?is)<(script|style|svg|noscript)[^>]*>.*?</\1>|<!--.*?-->", " ", t)
    for m in re.finditer(r"(?is)<a\b([^>]*)>(.*?)</a>", t):
        h = re.search(r"(?is)href\s*=\s*[\"']([^\"']+)", m[1])
        if not h or h[1].startswith(("#", "javascript", "mailto", "tel")):
            continue
        ti = re.search(r"(?is)(?:title|aria-label)\s*=\s*\"([^\"]+)\"", m[1])
        x = netto(m[2])
        if ti and len(netto(ti[1])) > len(x):
            x = netto(ti[1])
        yield up.urljoin(u, html.unescape(h[1]).strip()).split("#")[0], x, t[max(0, m.start() - 700):m.start()], t[m.end():m.end() + 700]


def data_vicina(prima, dopo, titolo):
    """Data di pubblicazione scritta accanto al titolo (non inventata: se non c'è resta vuota)."""
    for x in (dopo, prima[::1]):
        x = netto(re.sub(r"^[^<]*>", "", x))
        L = [(m.start(), m[1], m[2], m[3]) for m in re.finditer(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](20\d\d)\b", x)]
        L += [(m.start(), m[1], MESI.index(next(y for y in MESI if y.startswith(m[2].lower()[:3]))) + 1, m[3]) for m in re.finditer(r"\b(\d{1,2})\s+(gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)[a-z]*\.?\s+(20\d\d)\b", x, re.I)]
        if L:
            _, g, m, a = (min if x is not prima else max)(L)
            try:
                return dt.date(int(a), int(m), int(g)).isoformat()
            except ValueError:
                pass
    return ""


def leggi(ente):
    s, out, viste = Sito(ente["sito"]), {}, set()
    r = {**ente, "pagine": [], "note": s.note}
    try:
        u, t = s.pagina(s.base)
        coda, fatte = [], 0
        def esamina(u, t):
            n = 0
            for l, x, p, d in collegamenti(u, t):
                if len(x) > 25 and AVVISO.search(x) and not re.match(r"(?:bandi|avvisi|elenco|atti|informazioni|procedur)[^.]{0,60}$", x, re.I):
                    if l not in out:
                        out[l] = {"t": x[:400], "u": l, "g": data_vicina(p, d, x), "p": u}; n += 1
                if up.urlparse(l).netloc.lower().replace("www.", "").split(":")[0].split(".")[-2:] == s.host.replace("www.", "").split(".")[-2:] and l not in viste and not re.search(r"\.(?:pdf|docx?|zip|p7m|xlsx?|jpe?g|png)$", l, re.I):
                    for v, reg in PAGINE:
                        if reg.search(x) or reg.search(up.urlparse(l).path):
                            viste.add(l); coda.append((-v, len(coda), l)); break
            r["pagine"].append([u, n])
        if u:
            viste.add(u); esamina(u, t)
            for x in ("novita/avvisi", ):
                if s.base + x not in viste and s.base + x + "/" not in viste: viste.add(s.base + x); coda.append((-6, 999, s.base + x))
        while coda and fatte < 9:
            coda.sort(); _, _, l = coda.pop(0); fatte += 1
            u, t = s.pagina(l)
            if u: esamina(u, t)
    except Stop as e:
        r["stop"] = str(e)
    except Exception as e:
        r["errore"] = repr(e)[:160]
    r["avvisi"], r["richieste"] = list(out.values()), s.n
    return r


def testo_pdf(b):
    try:
        import io, logging, pypdf
        logging.disable(logging.CRITICAL)
        return "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(io.BytesIO(b)).pages[:12])
    except Exception:
        return ""


def dettaglio(s, a):
    """Apre l'avviso e i suoi allegati PDF (al massimo 4): testo, scadenza e pubblicazione scritte dall'ente."""
    import enti_avvisi as V
    det, allegati = {"letto": dt.date.today().isoformat(), "testo": ""}, []
    if s.rob is None:
        s.robots()
    if re.search(r"\.pdf(?:$|\?)", a["u"], re.I):
        allegati = [(a["u"], a["t"])]; pag = ""
    else:
        u, t = s.pagina(a["u"])
        if not u:
            det["nota"] = "pagina non leggibile"; return det
        corpo = re.search(r"(?is)<main\b.*?</main>|<article\b.*?</article>", t)
        corpo = corpo[0] if corpo and len(netto(corpo[0])) > 200 else t
        pag = netto(re.sub(r"(?is)<(nav|header|footer)\b.*?</\1>", " ", corpo))
        i = pag.lower().find(netto(a["t"]).lower()[:40]); pag = pag[max(0, i):][:9000]
        allegati = [(l, x) for l, x, _, _ in collegamenti(u, corpo) if re.search(r"\.pdf(?:$|\?)|/download|/allegat|/media/documento", l, re.I) and not V.MODULO.search(x)]
    doc = ""
    for l, x in list(dict(allegati).items())[:4]:
        if VIETATI.search(l) or not s.rob.can_fetch("GaraPronta", l):
            continue
        try:
            r, b = s.grezzo(l)
        except Exception:
            continue
        if b[:5] == b"%PDF-":
            p = re.sub(r"\s+", " ", testo_pdf(b))
            det.setdefault("doc", []).append({"u": l, "n": x[:120], "car": len(p)}); doc += " " + p[:30000]
    det["testo"] = (pag[:2500] + " " + doc[:2500]).strip()
    det["pub"] = V.pubblicato(pag)
    det["scad"], det["ora"] = V.scadenza(pag)
    if not det["scad"]:
        det["scad"], det["ora"] = V.scadenza(doc)
    det["cig"] = sorted(set(re.findall(r"\b[AB][A-F0-9]{9}\b", pag + doc)))[:6]
    return det


def approfondisci(A):
    """Per gli avvisi dei nostri settori, recenti o senza data e mai aperti: legge pagina e allegati. Poi segna quelli che ANAC ha già."""
    import enti_avvisi as V, ted_abbina as T
    oggi, per = dt.date.today(), collections.defaultdict(list)
    for a in A.values():
        if a.get("det") or not V.tipo(a) or V.ALTRO.search(a["t"]) or VIETATI.search(a["u"]):
            continue
        if a.get("g") and a["g"] < (oggi - dt.timedelta(120)).isoformat():
            continue
        anni = [int(x) for x in re.findall(r"20[12]\d", a["t"] + " " + a["u"])]
        if not a.get("g") and anni and max(anni) < oggi.year:
            continue
        per[up.urlparse(a["u"]).netloc].append(a)
    print("avvisi da aprire", sum(map(len, per.values())), "su", len(per), "siti")
    def lavora(x):
        s = Sito(x[1][0]["u"])
        for a in x[1][:40]:
            try:
                a["det"] = dettaglio(s, a)
            except Stop as e:
                a["det"] = {"letto": oggi.isoformat(), "testo": "", "nota": str(e)}; return
            except Exception as e:
                a["det"] = {"letto": oggi.isoformat(), "testo": "", "nota": repr(e)[:100]}
    with cf.ThreadPoolExecutor(24) as ex:
        list(ex.map(lavora, per.items()))
    anac = T.Anac((oggi - dt.timedelta(120)).isoformat())
    perente = collections.defaultdict(list)
    for x in anac.r:
        perente[x["cf"]].append(x); 
    n = 0
    for a in A.values():
        d = a.get("det")
        if not d or d.get("anac") or not d.get("testo"):
            continue
        w, e = T.parole(a["t"]), T.parole(a["ente"])
        trovato = any(c in anac.cig for c in d.get("cig") or [])
        if not trovato and len(w) >= 4:
            trovato = any(len(w & x["w"]) / len(w) >= .75 for x in anac.r if x["cf"] == a["cf"] or (e and x["e"] and len(e & x["e"]) / len(e | x["e"]) >= .75))
        if trovato:
            d["anac"] = True; n += 1
    print("aperti e letti", sum(1 for a in A.values() if (a.get("det") or {}).get("testo")), "· già su ANAC", n)


def enti():
    import garapronta as g
    E, S, out = json.load(gzip.open("indici/enti.json.gz", "rt")), json.load(gzip.open("indici/ipa_siti.json.gz", "rt")), {}
    for n, x in E.items():
        if x.get("cf") in S and g._COMUNI.get(g._norm(x.get("prov") or "")) in REGIONI and not re.search(r"ISTITUTO|LICEO|SCUOLA|DIREZIONE DIDATTICA|CONVITTO|\bI C\b|\bIIS\b|MINISTERO|ORDINE|ROTARY|AGENZIA NAZ|PRESIDENZA|ACEA|ANAS|CPIA|MUSEI|CARABINIERI", n):
            h = up.urlparse(S[x["cf"]]).netloc.lower()
            if h and not VIETATI.search(h):
                out.setdefault(h, {"ente": n, "cf": x["cf"], "reg": g._COMUNI[g._norm(x["prov"])], "sito": S[x["cf"]]})
    return list(out.values())


if __name__ == "__main__":
    L = enti(); print("enti con sito", len(L), collections.Counter(x["reg"] for x in L))
    if os.environ.get("SOLO_DETTAGLI"):
        D = json.load(gzip.open(FILE, "rt")); approfondisci(D["avvisi"]); gzip.open(FILE, "wt").write(json.dumps(D, ensure_ascii=False)); sys.exit()
    q = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else 0
    if q: L = L[::max(1, len(L) // q)][:q]
    oggi = dt.date.today().isoformat()
    vecchi = json.load(gzip.open(FILE, "rt")) if os.path.exists(FILE) else {"enti": {}, "avvisi": {}}
    with cf.ThreadPoolExecutor(24) as ex:
        R = list(ex.map(leggi, L))
    A, prima = vecchi["avvisi"], not vecchi["avvisi"]
    for r in R:
        noto = r["cf"] in vecchi["enti"]
        for a in r.pop("avvisi"):
            k = a["u"]
            if k not in A:
                A[k] = {**a, "ente": r["ente"], "cf": r["cf"], "reg": r["reg"], "visto": oggi, "base": not noto}   # base = c'era già al primo passaggio
            A[k]["ultimo"] = oggi
        vecchi["enti"][r["cf"]] = r
    if not os.environ.get("SOLO_ELENCO"):
        approfondisci(A)
    lim = (dt.date.today() - dt.timedelta(400)).isoformat()
    vecchi["avvisi"] = {k: a for k, a in A.items() if a["ultimo"] >= lim}
    gzip.open(FILE, "wt").write(json.dumps(vecchi, ensure_ascii=False))
    print("enti letti", len(R), "con avvisi", len({a["cf"] for a in A.values()}), "avvisi", len(A), "richieste", sum(r["richieste"] for r in R))
    print("fermati", collections.Counter(r.get("stop") for r in R if r.get("stop")), "errori", collections.Counter(re.sub(r"[^A-Za-z ]", "", r["errore"])[:60] for r in R if r.get("errore")).most_common(8))
