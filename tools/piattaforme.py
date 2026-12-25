"""Piattaforme pubbliche della famiglia TuttoGare/ASMECOMM (le stesse di inviti_live.py), in tutta Italia:
  - gare con stato "pubblicato" e scadenza futura, di ogni tipo (lavori, servizi, servizi tecnici)
  - albi dei professionisti (P) e dei fornitori (F) a cui ci si può iscrivere (riletti ogni 7 giorni)
Solo elenchi pubblici, come GaraPronta, con la pausa di 5 secondi per sito chiesta dal loro robots.txt. Un sito che rifiuta si salta e si annota.
Uso: python tools/piattaforme.py [quanti host]   Scrive indici/piattaforme.json.gz"""
import collections, concurrent.futures as cf, datetime as dt, gzip, html, json, os, re, sys, time, urllib.parse, urllib.request
sys.path[:0] = ["tools", "pipeline"]
from inviti_live import CTX, host_da_avvisi
UA = {"User-Agent": "GaraPronta/1.0 (+https://garapronta.github.io/garapronta/; garapronta@gmail.com) elenco pubblico procedure"}
FILE, PAUSA, FINE = "indici/piattaforme.json.gz", 5.1, time.time() + 60 * float(os.environ.get("MINUTI", "50"))
OGGI = dt.date.today()
testo = lambda x: re.sub(r"\s+", " ", html.unescape(html.unescape(re.sub(r"<[^>]+>", " ", str(x or ""))))).strip()


def ripara(t):
    """Accenti rovinati dalla piattaforma (Ã¨ -> è)."""
    if re.search("[ÃÂâ]", t):
        try:
            return t.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return t


def data(x):
    m = re.match(r"(\d\d)/(\d\d)/(\d{4})(?: (\d\d:\d\d))?", x or "")
    return (f"{m[3]}-{m[2]}-{m[1]}", m[4] or "") if m else ("", "")


class Host:
    def __init__(s, h):
        s.h, s.t = h, 0

    def get(s, p, **q):
        time.sleep(max(0, PAUSA - (time.time() - s.t))); s.t = time.time()
        u = f"https://{s.h}{p}" + ("?" + urllib.parse.urlencode(q) if q else "")
        return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30, context=CTX).read().decode("utf-8", "replace")

    def stato(s):
        """Codice del filtro "Pubblicato" di questa piattaforma, letto dalla sua pagina."""
        m = re.search(r"(?is)<select[^>]+id=[\"']filtroStatus[\"'].*?</select>", s.get("/gare/index.php"))
        op = {testo(b): a for a, b in re.findall(r"(?is)<option[^>]*value=[\"']([^\"']*)[\"'][^>]*>(.*?)</option>", m[0] if m else "")}
        return op

    def gare(s, stato):
        out = []
        for pag in range(12):
            d = json.loads(s.get("/gare/table.php", draw=1, start=pag * 50, length=50, stato=stato, tipologia="", criterio="", procedura="", ente="", somma_urgenza=0, finanza_progetto=0, pari_opportunita=0))
            R = d.get("data") or []
            for r in R:
                t = ripara(testo(r[5]))
                m = re.match(r"(?:Procedura: (.*?) )?Fase: (.*?) Tipologia: (Servizi Tecnici|Servizi tecnici|Servizi|Lavori|Forniture|Concessioni?|[A-Z][a-z]+)\s*:?\s*(.*)$", t)
                sc, ora = data(testo(r[8]))
                if not m or not sc or sc < OGGI.isoformat():
                    continue
                cod = (re.search(r"codice=(\d+)", str(r[5]) + str(r[-1])) or [None, None])[1]
                imp = re.sub(r"[^\d,]", "", testo(r[6])).replace(",", ".")
                out.append({"proc": m[1] or "", "fase": m[2], "nat": m[3], "t": m[4][:700], "cig": re.findall(r"\b[A-Z0-9]{10}\b", testo(r[3]))[:30], "imp": float(imp) if imp else None, "pub": data(testo(r[7]))[0], "scad": sc, "ora": ora,
                            "stato": testo(r[1]), "ente": ripara(testo(r[9])), "u": f"https://{s.h}/gare/dettaglio.php?codice={cod}" if cod else f"https://{s.h}/gare/index.php"})
            if len(R) < 50 or time.time() > FINE:
                break
        return out

    def albi(s):
        out = []
        for tip in "PF":
            d = json.loads(s.get("/albo_fornitori/table.php", draw=1, start=0, length=50, tipologia=tip, ente=""))
            for r in d.get("data") or []:
                celle = [ripara(testo(x)) for x in r]
                link = re.search(r"href=[\\\"']+([^\\\"' >]+)", " ".join(map(str, r)).replace("\\/", "/"))
                out.append({"tip": tip, "stato": celle[1], "id": celle[2], "t": celle[3][:500], "pub": data(celle[4])[0], "ente": celle[5] if len(celle) > 6 else "", "u": urllib.parse.urljoin(f"https://{s.h}/", link[1]) if link else f"https://{s.h}/archivio_{'professionisti' if tip == 'P' else 'albo'}/index.php"})
        return out


def leggi(h, vecchio):
    s, r = Host(h), dict(vecchio or {})
    r.pop("errore", None)
    if time.time() > FINE:
        r["errore"] = "tempo finito"; return h, r
    try:
        if not r.get("op"):
            r["op"] = s.stato()
        cod = next((v for k, v in r["op"].items() if re.match(r"pubblicat|attiv|in corso|aperte", k, re.I)), "")
        if "titolo" not in r:      # nome dell'ente scritto nel titolo della piattaforma ("Comune dell'Aquila - TUTTOGARE")
            r["titolo"] = ripara(re.sub(r"\s*[-–|]\s*TUTTOGARE.*$", "", testo((re.search(r"(?is)<title>(.*?)</title>", s.get("/index.php")) or ["", ""])[1]), flags=re.I))[:120]
            if re.fullmatch(r"(?i)\s*(tuttogare|asmecomm|homepage)?\s*", r["titolo"]):
                r["titolo"] = ""
        r["gare"], r["letto"] = s.gare(cod), OGGI.isoformat()
        if (r.get("albi_letti") or "") < (OGGI - dt.timedelta(6)).isoformat():
            r["albi"], r["albi_letti"] = s.albi(), OGGI.isoformat()
    except Exception as e:
        r["errore"] = repr(e)[:110]
    return h, r


if __name__ == "__main__":
    H = host_da_avvisi(365)
    H = {h: v for h, v in H.items() if "." in h}
    V = json.load(gzip.open(FILE, "rt")) if os.path.exists(FILE) else {}
    L = sorted(H, key=lambda h: (V.get(h, {}).get("letto", ""), -H[h]["n"]))
    if len(sys.argv) > 1 and sys.argv[1]:
        L = L[:int(sys.argv[1])]
    print("piattaforme", len(H), "da leggere", len(L), flush=True)
    with cf.ThreadPoolExecutor(8) as ex:
        for h, r in ex.map(lambda h: leggi(h, V.get(h)), L):
            r["reg"] = max(H[h]["reg"], key=H[h]["reg"].get) if H[h]["reg"] else None
            r["enti"] = H[h]["enti"] if len(H[h]["enti"]) < 4 else {}
            V[h] = r
    for h in list(V):
        V[h]["gare"] = [g for g in V[h].get("gare") or [] if g["scad"] >= OGGI.isoformat()]
        V[h]["albi"] = [a for a in V[h].get("albi") or []]
    gzip.open(FILE, "wt").write(json.dumps(V, ensure_ascii=False))
    G = [g for r in V.values() for g in r["gare"]]; A = [a for r in V.values() for a in r["albi"]]
    print("lette", sum(1 for h in L if V[h].get("letto") == OGGI.isoformat()), "errori", collections.Counter((V[h].get("errore") or "")[:60] for h in L if V[h].get("errore")).most_common(6))
    print("gare aperte", len(G), collections.Counter((g["proc"], g["fase"]) for g in G).most_common(14)); print(collections.Counter(g["nat"] for g in G), collections.Counter(g["stato"] for g in G))
    print("albi", len(A), collections.Counter((a["tip"], a["stato"]) for a in A).most_common(12)); print("filtri", collections.Counter(json.dumps(r.get("op"), ensure_ascii=False)[:300] for r in V.values()).most_common(3))
