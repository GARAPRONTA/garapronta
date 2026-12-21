"""Gare a inviti (procedure negoziate) degli ultimi 60 giorni viste sulle piattaforme telematiche pubbliche degli enti (famiglia TuttoGare/ASMECOMM).
Dal correttivo (D.Lgs. 209/2024, art. 50 c. 2-bis) le stazioni appaltanti pubblicano sul proprio sito l'avvio delle
procedure negoziate: queste gare NON sono sul portale ANAC (nessun bando), ma la piattaforma le elenca pubblicamente.
Il programma si presenta come GaraPronta, una richiesta al secondo, solo l'elenco pubblico (table.php).

Uso: python tools/inviti_live.py [file_host]   (senza file: host presi dagli avvisi ANAC degli ultimi 120 giorni)
Scrive indici/inviti_corso.json e aggiorna indici/inviti_visti.json.gz (prima volta che abbiamo visto ogni gara)."""
import glob, gzip, html, json, os, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
from datetime import date, datetime, timedelta

UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) elenco pubblico procedure"}
import ssl
try:   # piattaforme con catena Sectigo incompleta: certificati di certifi + intermedio/radice Sectigo pubblici (tools/ca)
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()
_CA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ca", "sectigo_r36_r46.pem")
if os.path.exists(_CA):
    CTX.load_verify_locations(_CA)
OGGI = date.today()


def host_da_avvisi(giorni=120):
    """Host della famiglia TuttoGare dagli avvisi ANAC, con l'ente (cf) e la regione più frequenti."""
    from garapronta import regione   # solo qui: il resto gira anche senza la pipeline
    H = {}
    lim = OGGI - timedelta(days=giorni)
    for f in sorted(glob.glob("data/*/*/*.json.gz")):
        m = re.search(r"data/(\d{4})/(\d\d)/(\d\d)", f)
        if not m or date(*map(int, m.groups())) < lim:
            continue
        for a in json.load(gzip.open(f, "rt")):
            l = a.get("link") or ""
            mh = re.match(r"https?://([^/:?#\s]+)", l)
            if not mh:
                continue
            h = mh.group(1).lower()
            if "acquistitelematici.it" in h:
                # Digital PA "Acquisti telematici": l'elenco pubblico delle negoziate in svolgimento esiste (/ws/tender/fe), ma ai
                # programmi risponde con una pagina di verifica anti-bot (21/12/2026). Non si aggira: famiglia esclusa finché
                # il gestore non ci autorizza. leggi_dpa() resta pronto.
                continue
            elif not ("/gare/dettaglio.php" in l or "tuttogare" in h or "asmecomm" in h):
                continue
            d = H.setdefault(h, {"n": 0, "enti": {}, "reg": {}})
            d["n"] += 1
            if a.get("cf_ente"):
                d["enti"][a["cf_ente"]] = a.get("ente") or ""
            for it in a.get("items") or []:
                r = regione(it)
                if r:
                    d["reg"][r] = d["reg"].get(r, 0) + 1
    return H


def leggi_dpa(host):
    """Digital PA: /ws/tender/fe con tipo 'negoziate-in-svolgimento' (e 'manifestazioni-interesse' = indagini)."""
    out = []
    for tipo, fase in (("negoziate-in-svolgimento", "Gara"), ("manifestazioni-interesse", "Indagine")):
        q = urllib.parse.quote(json.dumps({"type": [{"$or": tipo}]}, separators=(",", ":")))
        u = f"https://{host}/ws/tender/fe?$limit=50&$offset=0&$sort[]=publish_date+DESC&query={q}"
        d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=25, context=CTX).read())
        for x in d.get("data") or []:
            if "lavori" not in (x.get("tipo_fornitura") or {}):
                continue
            try:
                pub = datetime.strptime((x.get("publish_date") or "")[:10], "%Y-%m-%d").date()
            except ValueError:
                continue
            if (OGGI - pub).days > 60:
                continue
            sc = (x.get("expiring_date") or "")[:16]
            stato = x.get("stato") or ""
            cat = re.findall(r"llpp:([A-Z]{2}\s?\d+[A-Z-]*)", (x.get("cat_prevalente") or ""))
            out.append({"host": host, "codice": x.get("id"), "cig": x.get("cig") or x.get("cig_number") or None, "fase": fase,
                        "stato": "Pubblicato" if len(sc) == 16 and datetime.strptime(sc, "%Y-%m-%d %H:%M") > datetime.now() else (stato.replace("_", " ").capitalize() or "Scaduto"),
                        "titolo": (x.get("title") or x.get("oggetto") or "")[:300], "importo": x.get("importo_complessivo_gara"),
                        "pubblicata": pub.strftime("%d/%m/%Y"),
                        "scadenza": datetime.strptime(sc, "%Y-%m-%d %H:%M").strftime("%d/%m/%Y %H:%M") if len(sc) == 16 else None,
                        "ente": x.get("nome_ente") or "", "cf_ente": x.get("cf_ente"), "cat": cat[0].replace(" ", "") if cat else None,
                        "tipologia": x.get("tipologia"), "link": f"https://{host}/list/tender/{tipo}"})
        time.sleep(0.7)
    return out


def leggi(host):
    if host.startswith("dpa:"):
        return leggi_dpa(host[4:])
    out = []
    for pag in range(10):          # le piattaforme condivise (ASMECOMM) hanno molte gare: si sfoglia finché si resta nei 60 giorni
        righe, vecchie = _pagina(host, pag * 40)
        out += righe
        if vecchie or len(righe) < 40:
            return out
        time.sleep(0.7)
    return out


def _pagina(host, start):
    q = urllib.parse.urlencode({"draw": 1, "start": start, "length": 40, "stato": "", "tipologia": "L", "criterio": "",
                                "procedura": "negoziata", "ente": "", "somma_urgenza": 0, "finanza_progetto": 0, "pari_opportunita": 0})
    r = urllib.request.urlopen(urllib.request.Request(f"https://{host}/gare/table.php?{q}", headers=UA), timeout=25, context=CTX)
    d = json.loads(r.read())
    out, vecchie = [], False
    for row in d.get("data") or []:
        t = html.unescape(re.sub(r"<[^>]+>", " ", row[5] or ""))
        t = re.sub(r"\s+", " ", t).strip()
        fase = (re.search(r"Fase: (\w+)", t) or [None, ""])[1]
        tit = re.sub(r"^.*?Tipologia: [^ ]+( [a-z]+)? ", "", t).strip()
        cod = (re.search(r"codice=(\d+)", row[5] or "") or [None, None])[1]
        try:   # solo le procedure pubblicate negli ultimi 60 giorni (le piattaforme le ordinano dalla più recente)
            if (OGGI - datetime.strptime((row[7] or "")[:10], "%d/%m/%Y").date()).days > 60:
                vecchie = True
                continue
        except ValueError:
            pass
        out.append({"host": host, "codice": cod, "cig": (row[3] or "").strip() or None, "fase": fase, "stato": html.unescape(re.sub(r"<[^>]+>", "", row[1] or "")).strip(), "titolo": tit[:300],
                    "importo": row[6], "pubblicata": row[7], "scadenza": row[8], "ente": html.unescape(row[9] or "").strip(),
                    "link": f"https://{host}/gare/dettaglio.php?codice={cod}" if cod else f"https://{host}/gare/index.php"})
    return out, vecchie


def main():
    if len(sys.argv) > 1:
        H = {h: {"n": 0, "enti": {}, "reg": {}} for h in open(sys.argv[1]).read().split()}
    else:
        H = host_da_avvisi()
    gare, err, t0 = [], {}, time.time()
    for i, h in enumerate(sorted(H)):
        try:
            for g in leggi(h):
                info = H[h]
                g["regione_host"] = max(info["reg"], key=info["reg"].get) if info["reg"] else None
                gare.append(g)
        except Exception as e:
            err[h] = str(e)[:80]
        time.sleep(0.7)
        if i % 100 == 0:
            print(f"  {i}/{len(H)} host, {len(gare)} gare, {len(err)} errori, {time.time() - t0:.0f}s", flush=True)
    os.makedirs("indici", exist_ok=True)
    vp = "indici/inviti_visti.json.gz"
    visti = json.load(gzip.open(vp, "rt")) if os.path.exists(vp) else {}
    for g in gare:
        k = g["cig"] or f'{g["host"]}#{g["codice"]}'
        g["visto_dal"] = visti.setdefault(k, str(OGGI))
    json.dump(visti, gzip.open(vp, "wt"), separators=(",", ":"))
    json.dump({"aggiornato": datetime.now().isoformat(timespec="minutes"), "host_letti": len(H), "host_errori": len(err),
               "gare": gare, "errori": err}, open("indici/inviti_corso.json", "w"), ensure_ascii=False, indent=0)
    import collections
    print(f"host {len(H)} · procedure negoziate degli ultimi 60 giorni {len(gare)} · errori {len(err)}")
    print("  per fase:", dict(collections.Counter(g["fase"] for g in gare)), "· per stato:", dict(collections.Counter(g["stato"] for g in gare)))


if __name__ == "__main__":
    main()
