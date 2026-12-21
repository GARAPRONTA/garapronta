"""Programmi triennali dei lavori pubblici (art. 37 D.Lgs. 36/2023): i lavori che ogni ente ha messo in programma,
con l'anno in cui conta di avviarli. Fonte: consultazione pubblica del MIT, Servizio Contratti Pubblici
(serviziocontrattipubblici.it, servizio WSConsultProg usato dalla pagina di consultazione). Il programma si presenta come
GaraPronta, una richiesta ogni 0,4 s, solo dati pubblici. Si scarica ogni programma una volta sola (cache per id).

Scrive indici/programmi_v2/<regione>.json.gz: per ogni ente l'ultimo programma 2026/2028 o successivo e i suoi interventi."""
import gzip, json, os, re, ssl, sys, time, urllib.request
from datetime import date

try:   # il sito del MIT manda una catena Sectigo che alcuni sistemi non hanno: si usano i certificati di certifi
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()

UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) consultazione programmi triennali"}
B = "https://www.serviziocontrattipubblici.it/WSConsultProg/rest/Programmi"
REG = {"001": "Piemonte", "002": "Valle d'Aosta", "003": "Lombardia", "004": "Trentino-Alto Adige", "005": "Veneto",
       "006": "Friuli-Venezia Giulia", "007": "Liguria", "008": "Emilia-Romagna", "009": "Toscana", "010": "Umbria",
       "011": "Marche", "012": "Lazio", "013": "Abruzzo", "014": "Molise", "015": "Campania", "016": "Puglia",
       "017": "Basilicata", "018": "Calabria", "019": "Sicilia", "020": "Sardegna"}
# Tabella E.2 dello schema ministeriale (allegato I.5): livello di progettazione
LIVELLO = {"1": "documento di fattibilità delle alternative progettuali", "5": "documento di indirizzo della progettazione",
           "2": "progetto di fattibilità tecnico-economica", "4": "progetto esecutivo"}
ANNO_MIN = date.today().year          # programmi il cui triennio parte da quest'anno in poi
CACHE = "/tmp/progcache"
os.makedirs(CACHE, exist_ok=True)
os.makedirs("indici/programmi_v2", exist_ok=True)
t0 = time.time()
BUDGET = float(os.environ.get("BUDGET_MIN", "240")) * 60   # oltre, si salva quello che c'è e si riprende alla volta dopo (cache)


def req(url, body=None):
    for prova in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                                              headers={**UA, "Content-Type": "application/json"} if body is not None else UA,
                                                              method="POST" if body is not None else "GET"), timeout=60, context=CTX)
            return json.loads(r.read())
        except Exception as e:
            if prova == 3:
                raise
            time.sleep(5 * (prova + 1))


def lista(reg):
    out, off = {}, 0
    while True:
        d = req(f"{B}/Lista?page_limit=500&offset={off}", {"limit": 500, "offset": off, "regioneSA": reg, "tipoProg": "1"})
        for x in d.get("data") or []:
            out[x["id"]] = x
        off += 500
        time.sleep(0.4)
        if off >= (d.get("total") or 0) or not d.get("data"):
            return list(out.values())


def euro_int(x):
    """Costo totale dell'intervento come nella scheda D del programma: risorse di tutte le annualità + spese già sostenute
    (verificato sul PDF ufficiale: Teramo, CUI L00174750679202300002 = 9.360.000)."""
    return (sum((x.get(k) or 0) for k in x if k.startswith("risorse") and isinstance(x.get(k), (int, float)))
            + (x.get("speseSostenute") or 0))


def main():
    regioni = sys.argv[1:] or list(REG)
    for reg in regioni:
        if time.time() - t0 > BUDGET:
            print("tempo finito: le altre regioni alla prossima volta", flush=True)
            break
        L = lista(reg)
        scelti = {}
        for x in L:
            m = re.search(r"(\d{4})/(\d{4})", x.get("short_description") or "")
            if not m or int(m.group(1)) < ANNO_MIN:
                continue
            k = x.get("name") or x["id"]
            if k not in scelti or (int(m.group(1)), int(x["id"])) > scelti[k][0]:
                scelti[k] = ((int(m.group(1)), int(x["id"])), x)
        enti = []
        for (_, x) in scelti.values():
            cp = f"{CACHE}/{x['id']}.json"
            if os.path.exists(cp):
                p = json.load(open(cp))
            elif time.time() - t0 > BUDGET:
                continue
            else:
                try:
                    p = req(f"{B}/Xml?id={x['id']}")
                except Exception as e:
                    print("  errore", x["id"], e, flush=True)
                    continue
                json.dump(p, open(cp, "w"))
                time.sleep(0.4)
            anno = p.get("anno") or 0
            inter = []
            for i in p.get("interventi") or []:
                imp = euro_int(i)
                inter.append({"cui": i.get("cui"), "cup": i.get("cup"), "d": (i.get("descrizione") or "").strip()[:400],
                              "istat": i.get("istat"), "anno": anno + (i.get("anno") or 1) - 1, "imp": round(imp),
                              "liv": LIVELLO.get(str(i.get("statoProgettazione") or "")), "mese": i.get("meseAvvioProcedura"),
                              "prio": i.get("priorita"), "fin": i.get("finalita"), "cop": i.get("coperturaFinanziaria")})
            if inter:
                enti.append({"id": x["id"], "ente": x.get("name"), "cf": p.get("codiceFiscaleSA"), "titolo": p.get("descrizione"),
                             "anno": anno, "adozione": p.get("dataAdozione"), "approvazione": p.get("dataApprovazione"),
                             "atto": p.get("urlAttoApprovazione") or p.get("urlAttoAdozione"), "interventi": inter})
        json.dump({"regione": REG[reg], "aggiornato": str(date.today()), "programmi_in_elenco": len(L), "enti": enti,
                   "fonte": "MIT - Servizio Contratti Pubblici, consultazione programmi triennali (art. 37 D.Lgs. 36/2023)"},
                  gzip.open(f"indici/programmi_v2/{REG[reg].lower().replace(' ', '-').replace(chr(39), '')}.json.gz", "wt"),
                  ensure_ascii=False, separators=(",", ":"))
        print(f"[{time.time() - t0:5.0f}s] {REG[reg]}: {len(L)} programmi di lavori, {len(enti)} enti con programma dal {ANNO_MIN}, "
              f"{sum(len(e['interventi']) for e in enti)} interventi", flush=True)


if __name__ == "__main__":
    main()
