"""Motore "quanto si ribassa per vincere": GARE GEMELLE, non fasce.

Per una gara nuova cerca, tra le gare di lavori aggiudicate (ANAC, indici/esiti_lavori.csv.gz), quelle più simili:
stessa procedura (aperta / negoziata) e stesso criterio (prezzo più basso / offerta più vantaggiosa) obbligatori; poi pesa
stesso ente, provincia, regione, categoria prevalente, tipo di lavoro (dall'oggetto), CPV, importo vicino e gare recenti.
Fuori dalla stessa macro-area (Nord, Centro, Sud) le gare pesano molto meno.
Il ribasso atteso è la mediana pesata delle 60 gare più simili; l'intervallo è il 25°-75° percentile pesato.

Pesi scelti con un test sullo storico (tools/test_ribassi.py): per ogni gara del 2025 il ribasso è stato "previsto" usando solo
le gare aggiudicate PRIMA della sua pubblicazione. Risultato sul secondo semestre 2025 (gare mai viste in fase di taratura):
  aperte al prezzo più basso: errore medio 1,9 punti (mediana 0,8), 79% delle previsioni entro ±3 punti - metodo precedente 4,9
  negoziate al prezzo più basso: errore medio 6,8 punti: dipende da quante imprese offrono -> si mostrano scenari
  offerta più vantaggiosa: errore medio 6,8-7,8 punti, e il prezzo pesa poco sul punteggio
"""
import csv, gzip, math, os, re
from datetime import date, datetime

PESI = {"prov": 0.70, "reg": 2.02, "ita": 3.36, "macro": 3.0, "cat": 0.46, "tipo": 1.41, "cpv": 0.16, "imp": 2.91, "eta": 0.40, "k": 60}
NORD = {"PIEMONTE", "VALLE D'AOSTA", "LOMBARDIA", "LIGURIA", "VENETO", "FRIULI VENEZIA GIULIA", "EMILIA ROMAGNA",
        "PROVINCIA AUTONOMA DI TRENTO", "PROVINCIA AUTONOMA DI BOLZANO"}
CENTRO = {"TOSCANA", "UMBRIA", "MARCHE", "LAZIO", "ABRUZZO", "MOLISE", "SARDEGNA"}


def macro(reg):
    r = (reg or "").upper()
    return "N" if r in NORD else "C" if r in CENTRO else "S"
# errore medio misurato nel test (secondo semestre 2025), per dire al cliente quanto fidarsi
ERRORE = {("prezzo", "aperta"): 1.9, ("prezzo", "negoziata"): 6.8, ("prezzo", "altro"): 5.9,
          ("oepv", "aperta"): 6.8, ("oepv", "negoziata"): 7.8}
TIPI = [("cimitero", r"cimiter"), ("illuminaz", r"illuminaz|pubblica illuminazione"), ("verde", r"verde|parco|giardin|alberat"),
        ("sport", r"stadio|campo sport|impianto sport|piscina"), ("ponte", r"ponte|viadott|cavalcavia"),
        ("idraulica", r"fogn|idric|acquedott|depurat|condott|rete idrica|fossi|canal|alveo|fiume|torrent"),
        ("edificio", r"edifici|fabbricat|immobil|palazz|ristruttur|riqualificaz.*energ|efficientament"),
        ("scuola", r"scuol|istitut|scolastic|asilo|palestra|liceo"),
        ("frane", r"frana|dissesto|idrogeolog|versante|consolidament|muro di sostegno|scarpat|paramass"),
        ("asfalti", r"asfalt|bitum|pavimentaz.*strad|manto stradal|tappetin|fresatur|rifaciment.*strad|manutenzione.*strad|viabilit")]
_D = {}


def tipo_lavoro(testo):
    t = (testo or "").lower()
    out = "altro"
    for k, rx in TIPI:          # stesso ordine di priorità del test: l'ultimo che corrisponde vince
        if re.search(rx, t):
            out = k
    return out


def _crit(s):
    s = (s or "").upper()
    return "prezzo" if re.search(r"MINOR PREZZO|PREZZO PI", s) else "oepv" if "QUALIT" in s else "altro"


def _proc(s):
    s = (s or "").upper()
    return "aperta" if "APERTA" in s else "negoziata" if "NEGOZIATA" in s else "ristretta" if "RISTRETTA" in s else "altro"


def _data(s):
    try:
        d = datetime.strptime((s or "")[:10], "%Y-%m-%d").date()
        return d if date(2023, 1, 1) <= d <= date(2026, 12, 31) else None
    except ValueError:
        return None


def carica(path="indici/esiti_lavori.csv.gz"):
    if "r" in _D:
        return _D["r"]
    righe, cpv_nomi = [], {}
    try:
        f = gzip.open(path, "rt", encoding="utf-8")
    except OSError:
        _D["r"] = []
        return []
    for x in csv.DictReader(f, delimiter=";"):
        try:
            rib, imp = float(x["rib"]), float(x["importo"] or 0)
        except ValueError:
            continue
        dp = _data(x.get("data_pub"))
        if not (0.01 <= rib < 60) or imp <= 1000 or not dp:
            continue
        da = _data(x.get("data_agg")) or date.fromordinal(dp.toordinal() + 90)
        cpv = (x.get("cod_cpv") or "")
        if x.get("descrizione_cpv"):
            cpv_nomi.setdefault(x["descrizione_cpv"].strip().lower(), cpv)
        try:
            n = int(float(x.get("offerte") or 0)) or int(float(x.get("offerenti") or 0))
        except ValueError:
            n = 0
        righe.append({"cf": x["cf"], "prov": x["provincia"], "reg": x["regione"], "mac": macro(x["regione"]), "cat": x["cat"], "crit": _crit(x["criterio"]),
                      "proc": _proc(x["procedura"]), "tipo": tipo_lavoro(x["oggetto"]), "cpv5": cpv[:5], "cpv3": cpv[:3],
                      "limp": math.log10(imp), "imp": imp, "da": da, "rib": rib, "n": n, "ente": x["ente"],
                      "ogg": (x["oggetto"] or "")[:110], "vinc": (x.get("vincitori") or "")[:80]})
    _D["r"], _D["cpv"] = righe, cpv_nomi
    return righe


def _wq(coppie, q):
    coppie = sorted(coppie)
    tot = sum(w for _, w in coppie)
    acc = 0.0
    for v, w in coppie:
        acc += w
        if acc / tot >= q:
            return round(v, 2)
    return round(coppie[-1][0], 2)


def stima(cf, prov, reg, cat, importo, crit, proc, testo, cpv="", oggi=None):
    """Ribasso atteso per una gara. crit: 'prezzo' / 'oepv' / None; proc: 'aperta' / 'negoziata' / ...
    Restituisce None se le gare gemelle sono meno di 6."""
    R = carica()
    if not R or not importo or not cat:
        return None
    oggi = oggi or date.today()
    cat, tipo = cat.replace(" ", ""), tipo_lavoro(testo)
    if cpv and not re.match(r"\d{5}", cpv):
        cpv = (_D.get("cpv") or {}).get(cpv.strip().lower(), "")
    cpv5, cpv3, li, mac = cpv[:5], cpv[:3], math.log10(importo), macro(reg)
    P = PESI
    cand = []
    for x in R:
        if x["proc"] != proc or (crit and x["crit"] != crit) or x["da"] >= oggi:
            continue
        pen = (0.0 if (cf and x["cf"] == cf) else P["prov"] if (prov and x["prov"] == prov) else P["reg"] if (reg and x["reg"] == reg)
               else P["ita"] if x["mac"] == mac else P["ita"] + P["macro"])
        pen += 0 if x["cat"] == cat else P["cat"]
        pen += 0 if x["tipo"] == tipo else P["tipo"]
        pen += 0 if (cpv5 and x["cpv5"] == cpv5) else P["cpv"] / 2 if (cpv3 and x["cpv3"] == cpv3) else P["cpv"]
        pen += P["imp"] * abs(x["limp"] - li)
        pen += P["eta"] * max(0, (oggi - x["da"]).days / 365)
        cand.append((pen, x))
    if len(cand) < 6:
        return None
    cand.sort(key=lambda t: t[0])
    top = cand[:P["k"]]
    cw = [(x["rib"], math.exp(-p)) for p, x in top]
    med, p25, p75 = _wq(cw, .5), _wq(cw, .25), _wq(cw, .75)
    # scenari per numero di offerte (decisivi nelle negoziate): stesse gemelle, allargate a 200
    larghe = cand[:200]
    scen = []
    for lo, hi, txt in [(1, 2, "1-2 offerte"), (3, 5, "3-5 offerte"), (6, 10, "6-10 offerte"), (11, 10**6, "più di 10 offerte")]:
        z = [(x["rib"], math.exp(-p)) for p, x in larghe if lo <= x["n"] <= hi]
        if len(z) >= 8 and proc == "negoziata":
            scen.append({"quando": txt, "med": _wq(z, .5), "n": len(z)})
    nn = sorted(x["n"] for _, x in top if x["n"])
    simili = [{"d": x["da"].strftime("%Y-%m"), "ente": x["ente"], "prov": x["prov"], "g": x["ogg"], "i": round(x["imp"]),
               "r": round(x["rib"], 2), "o": x["n"] or None, "v": x["vinc"], "stesso_ente": bool(cf) and x["cf"] == cf}
              for _, x in top[:10]]
    zona = ("stesso ente" if any(s["stesso_ente"] for s in simili[:5]) else
            "stessa provincia" if prov and sum(x["prov"] == prov for _, x in top[:10]) >= 5 else
            "stessa regione" if reg and sum(x["reg"] == reg for _, x in top[:10]) >= 5 else
            "stessa area d'Italia" if sum(x["mac"] == mac for _, x in top[:10]) >= 5 else "gare simili in Italia")
    err = ERRORE.get((crit or "", proc))
    affid = ("alta" if err is not None and err <= 2.5 else "media" if err is not None and err <= 5 else "bassa")
    return {"med": med, "p25": p25, "p75": p75, "n": len(top), "offerte_tipiche": nn[len(nn) // 2] if nn else None,
            "simili": simili, "scenari": scen, "affidabilita": affid, "errore_storico": err, "zona": zona,
            "crit": crit, "proc": proc, "tipo": tipo}
