"""Motore "quanto si ribassa per vincere": GARE GEMELLE, non fasce.

Per una gara nuova cerca, tra le gare di lavori aggiudicate (ANAC, indici/esiti_lavori.csv.gz), quelle più simili:
stessa procedura (aperta / negoziata) e stesso criterio (prezzo più basso / offerta più vantaggiosa) obbligatori; poi pesa
stesso ente, provincia, regione, categoria prevalente, tipo di lavoro (dall'oggetto), CPV, importo vicino e gare recenti.
Fuori dalla stessa macro-area (Nord, Centro, Sud) le gare pesano molto meno.
Il ribasso atteso è la mediana pesata delle gare più simili; l'intervallo è il 25°-75° percentile pesato.

DAL 19/12/2026 (richiesta di Pierfranco: "più vicine e più uguali"): stessa categoria SOA prevalente OBBLIGATORIA e,
al posto di provincia/regione/macro-area, la DISTANZA IN KM tra il comune dei lavori e quello di ogni gara passata
(indici/comuni_coord.json; se manca il comune, baricentro della provincia o della regione). Pescara non vale come
Scurcola Marsicana solo perché sono in Abruzzo. Verifica sullo storico (tools/test_ribassi/vicine.py, secondo semestre 2025,
2.000 gare mai viste): errore medio 6,32 -> 6,26 punti, errore mediano 4,58 -> 4,43, entro ±3 punti 35,6% -> 38,4%;
aperte al prezzo più basso 2,08 -> 2,04. Se le gare della stessa categoria sono meno di 8 si allarga alle altre categorie
con forte penalità e la scheda lo dice.

Pesi scelti con un test sullo storico (tools/test_ribassi.py): per ogni gara del 2025 il ribasso è stato "previsto" usando solo
le gare aggiudicate PRIMA della sua pubblicazione. Risultato sul secondo semestre 2025 (gare mai viste in fase di taratura):
  aperte al prezzo più basso: errore medio 1,9 punti (mediana 0,8), 79% delle previsioni entro ±3 punti - metodo precedente 4,9
  negoziate al prezzo più basso: errore medio 6,8 punti: dipende da quante imprese offrono -> si mostrano scenari
  offerta più vantaggiosa: errore medio 6,8-7,8 punti, e il prezzo pesa poco sul punteggio
"""
import csv, gzip, json, math, os, re, unicodedata
from datetime import date, datetime

PESI2 = {"min": 8, "km": 1.5, "km0": 20.0, "km_ignoto": 300.0, "ente": 1.0, "cat_altra": 3.0, "tipo": 1.41, "cpv": 0.16,
         "imp": 2.91, "eta": 0.40, "k": 30}     # tarati in tools/test_ribassi/vicine.py (best_vicine.json)
# Offerta più vantaggiosa: pesi ritarati il 21/12/2026 (tools/test_ribassi/ricerca_v3.py): conta molto lo STESSO ENTE e si usa
# la MEDIA delle 7 gare più simili. 2o semestre 2025: negoziate 7,38 -> 6,58 punti (differenza certa al 95%), aperte 6,94 -> 6,82.
# Al prezzo più basso nessuna ritaratura migliora (differenze dentro il caso): restano i pesi e la mediana delle 10.
PESI_OEPV = {"min": 8, "km": 0.75, "km0": 20.0, "km_ignoto": 300.0, "ente": 4.0, "cat_altra": 3.99, "tipo": 1.06, "cpv": 0.06,
             "imp": 2.91, "eta": 0.0, "k": 30, "mostra": 7, "stat": "media"}
PESI = {"prov": 0.70, "reg": 2.02, "ita": 3.36, "macro": 3.0, "cat": 0.46, "tipo": 1.41, "cpv": 0.16, "imp": 2.91, "eta": 0.40, "k": 60}
NORD = {"PIEMONTE", "VALLE D'AOSTA", "LOMBARDIA", "LIGURIA", "VENETO", "FRIULI VENEZIA GIULIA", "EMILIA ROMAGNA",
        "PROVINCIA AUTONOMA DI TRENTO", "PROVINCIA AUTONOMA DI BOLZANO"}
CENTRO = {"TOSCANA", "UMBRIA", "MARCHE", "LAZIO", "ABRUZZO", "MOLISE", "SARDEGNA"}


def macro(reg):
    r = (reg or "").upper()
    return "N" if r in NORD else "C" if r in CENTRO else "S"
# errore medio misurato nel test (secondo semestre 2025), per dire al cliente quanto fidarsi
# Dal 21/12/2026 (Pierfranco: "dare i dati all'impresa, niente ribasso consigliato"): il numero mostrato è la MEDIANA DELLE
# 10 GARE PIÙ SIMILI, le stesse elencate nella scheda, così l'impresa può verificarlo riga per riga. Niente modello.
# Errore misurato senza guardare il futuro (tools/test_ribassi/backtest_v2.py, 2o semestre 2025, 3.806 gare):
# scostamento medio e mediano (punti) tra questo valore e il ribasso vero di aggiudicazione.
ERRORE = {("prezzo", "aperta"): 2.1, ("prezzo", "negoziata"): 6.9, ("prezzo", "altro"): 5.9,
          ("oepv", "aperta"): 6.8, ("oepv", "negoziata"): 6.6}
ERRORE_MED = {("prezzo", "aperta"): 0.9, ("prezzo", "negoziata"): 5.0, ("oepv", "aperta"): 4.6, ("oepv", "negoziata"): 5.2}
USA_MODELLO = False     # il modello resta nel codice ma non decide più il numero mostrato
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


def _geo():
    if "g" not in _D:
        try:
            _D["g"] = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "indici", "comuni_coord.json")))
        except Exception:
            _D["g"] = {"comuni": {}, "province": {}, "regioni": {}, "nomi": {}}
    return _D["g"]


def _k(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z]", "", s)


def posizione(istat="", comune="", prov="", reg=""):
    """(lat, lon) dei lavori: comune ISTAT, poi nome del comune (+ provincia), poi baricentro della provincia, poi della regione."""
    G = _geo()
    c = str(istat or "").split(".")[0].strip()
    if c and c.zfill(6) in G["comuni"]:
        return tuple(G["comuni"][c.zfill(6)])
    if comune:
        p = G["nomi"].get(_k(comune) + "|" + _k(prov)) or G["nomi"].get(_k(comune))
        if p:
            return tuple(p)
    p = G["province"].get((prov or "").upper())
    if p:
        return tuple(p)
    r = (reg or "").upper().replace("-", " ")
    for k, v in G["regioni"].items():
        if r and k.startswith(r[:8]):
            return tuple(v)
    return None


def distanza(a, b):
    if not a or not b:
        return None
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, h)))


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
                      "ogg": (x["oggetto"] or "")[:110], "vinc": (x.get("vincitori") or "")[:80],
                      "pos": posizione(x.get("luogo_istat"), "", x.get("provincia"), x.get("regione"))})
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


def _modello():
    """Modello addestrato (tools/test_ribassi/addestra.py): None se manca il file o scikit-learn/pandas."""
    if "m" not in _D:
        _D["m"] = None
        try:
            import pickle
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "indici", "modello_ribassi.pkl")
            if os.path.exists(p):
                _D["m"] = pickle.load(open(p, "rb"))
        except Exception as ex:
            print(f"[ribassi] modello non caricato, uso le gemelle: {ex!r}"[:200])
    return _D["m"]


def _mediana(v):
    v = sorted(v)
    return (v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2) if v else float("nan")


def previsione_modello(cf, reg, cat, crit, proc, tipo, li, med, p25, p75, top, oggi):
    """Ribasso previsto dal modello e intervallo 80% tarato sulle gare del 2025 mai viste. None se non applicabile."""
    M = _modello()
    if not M or crit not in ("prezzo", "oepv"):
        return None
    import pandas as pd
    R = carica()
    ente = [x for x in R if cf and x["cf"] == cf and x["da"] < oggi]
    en = [x["n"] for x in ente if x["n"]]
    ep = [x["rib"] for x in ente if x["proc"] == proc]
    gn = [x["n"] for _, _, x in top if x["n"]]
    riga = {"g_med": med, "g_p25": p25, "g_p75": p75, "g_n": _mediana(gn) if gn else float("nan"),
            "ente_med": _mediana([x["rib"] for x in ente]) if len(ente) >= 2 else float("nan"),
            "ente_n": _mediana(en) if len(ente) >= 2 and en else float("nan"),
            "ente_proc_med": _mediana(ep) if len(ep) >= 2 else float("nan"),
            "limp": li, "proc": proc, "crit": crit, "cat": cat, "tipo": tipo, "reg": (reg or "").upper(), "mese": oggi.month - 1}
    X = pd.DataFrame([riga])[M["colonne"]]
    for c, cats in M["categorie"].items():
        X[c] = pd.Categorical(X[c], categories=cats)
    mod = M["modelli"]
    off = M["offset_80"].get(proc, M["offset_80"]["_"])
    m = float(mod["med"].predict(X)[0])
    lo = max(0.0, float(mod["q10"].predict(X)[0]) - off)
    hi = float(mod["q90"].predict(X)[0]) + off
    return {"med": round(m, 2), "lo80": round(min(lo, m), 1), "hi80": round(max(hi, m), 1),
            "verifica": (M.get("verifica") or {}), "addestrato": M.get("addestrato")}


def stima(cf, prov, reg, cat, importo, crit, proc, testo, cpv="", oggi=None, comune=""):
    """Ribasso atteso per una gara. crit: 'prezzo' / 'oepv' / None; proc: 'aperta' / 'negoziata' / ...
    comune: comune dei lavori (dato ANAC "istat", es. "ISOLA DEL GRAN SASSO D'ITALIA"); prov: provincia.
    Gemelle: stessa procedura, stesso criterio, STESSA CATEGORIA SOA, pesate per distanza in km, tipo di lavoro, importo, età.
    Restituisce None se le gare gemelle sono meno di 6."""
    R = carica()
    if not R or not importo or not cat:
        return None
    oggi = oggi or date.today()
    cat, tipo = cat.replace(" ", ""), tipo_lavoro(testo)
    if cpv and not re.match(r"\d{5}", cpv):
        cpv = (_D.get("cpv") or {}).get(cpv.strip().lower(), "")
    cpv5, cpv3, li = cpv[:5], cpv[:3], math.log10(importo)
    qui = posizione("", comune, prov, reg)
    P = PESI_OEPV if crit == "oepv" else dict(PESI2, mostra=10, stat="mediana")
    base = [x for x in R if x["proc"] == proc and (not crit or x["crit"] == crit) and x["da"] < oggi]
    pool = [x for x in base if x["cat"] == cat]
    stessa_cat = len(pool) >= P["min"]
    if not stessa_cat:
        pool = base
    cand = []
    for x in pool:
        d = distanza(qui, x["pos"])
        pen = P["km"] * math.log1p((P["km_ignoto"] if d is None else d) / P["km0"])
        if cf and x["cf"] == cf:
            pen -= P["ente"]
        if not stessa_cat and x["cat"] != cat:
            pen += P["cat_altra"]
        pen += 0 if x["tipo"] == tipo else P["tipo"]
        pen += 0 if (cpv5 and x["cpv5"] == cpv5) else P["cpv"] / 2 if (cpv3 and x["cpv3"] == cpv3) else P["cpv"]
        pen += P["imp"] * abs(x["limp"] - li)
        pen += P["eta"] * max(0, (oggi - x["da"]).days / 365)
        cand.append((pen, d, x))
    if len(cand) < 6:
        return None
    cand.sort(key=lambda t: t[0])
    top = cand[:P["k"]]
    cw = [(x["rib"], math.exp(-p)) for p, _, x in top]
    distrib = [(round(x["rib"], 3), math.exp(-p), x["n"]) for p, _, x in top]
    med, p25, p75 = _wq(cw, .5), _wq(cw, .25), _wq(cw, .75)
    larghe = cand[:200]
    scen = []
    for lo, hi, txt in [(1, 2, "1-2 offerte"), (3, 5, "3-5 offerte"), (6, 10, "6-10 offerte"), (11, 10**6, "più di 10 offerte")]:
        z = [(x["rib"], math.exp(-p)) for p, _, x in larghe if lo <= x["n"] <= hi]
        if len(z) >= 8 and proc == "negoziata":
            scen.append({"quando": txt, "med": _wq(z, .5), "n": len(z)})
    dieci = sorted(x["rib"] for _, _, x in top[:P["mostra"]])

    def _pc(v, q):
        k = (len(v) - 1) * q; f = int(k); c = min(f + 1, len(v) - 1)
        return v[f] + (v[c] - v[f]) * (k - f)
    med, p25, p75 = (sum(dieci) / len(dieci) if P["stat"] == "media" else _pc(dieci, .5)), _pc(dieci, .25), _pc(dieci, .75)
    nn = sorted(x["n"] for _, _, x in top[:P["mostra"]] if x["n"])
    simili = [{"d": x["da"].strftime("%Y-%m"), "ente": x["ente"], "prov": x["prov"], "g": x["ogg"], "i": round(x["imp"]),
               "r": round(x["rib"], 2), "o": x["n"] or None, "v": x["vinc"], "stesso_ente": bool(cf) and x["cf"] == cf,
               "cat": x["cat"], "km": None if d is None else round(d)}
              for _, d, x in top[:P["mostra"]]]
    dist = sorted(d for _, d, _ in top[:P["mostra"]] if d is not None)
    raggio = round(dist[len(dist) // 2]) if dist else None
    zona = (f"stessa categoria {cat}" if stessa_cat else f"poche gare {cat}: incluse altre categorie") + \
           ("" if raggio is None else ", per metà nello stesso comune o in quelli accanto" if raggio < 8 else f", per metà entro {raggio} km")
    err = ERRORE.get((crit or "", proc))
    affid = ("alta" if err is not None and err <= 2.5 else "media" if err is not None and err <= 5 else "bassa")
    out = {"med": round(med, 2), "p25": round(p25, 2), "p75": round(p75, 2), "min": round(dieci[0], 2), "max": round(dieci[-1], 2), "n": len(dieci), "stat": P["stat"],
           "errore_mediano": ERRORE_MED.get((crit or "", proc)), "offerte_tipiche": nn[len(nn) // 2] if nn else None,
           "simili": simili, "scenari": scen, "affidabilita": affid, "errore_storico": err, "zona": zona,
           "crit": crit, "proc": proc, "tipo": tipo, "stessa_categoria": stessa_cat, "raggio_km": raggio, "med_gemelle": med,
           "_distrib": distrib}
    if not USA_MODELLO:
        return out
    try:
        pm = previsione_modello(cf, reg, cat, crit, proc, tipo, li, med, p25, p75, top, oggi)
    except Exception as ex:
        print(f"[ribassi] modello non usato: {ex!r}"[:200])
        pm = None
    if pm:
        # numero centrale: per ogni tipo di gara quello che nella verifica (gare 2025 mai viste) è andato più vicino alla
        # realtà; es. aperte al prezzo più basso: gemelle 1,98 punti contro modello 2,22 -> restano le gemelle
        v = (pm["verifica"].get("per_procedura") or {}).get(f"{crit}/{proc}") or {}
        usa_modello = not (v.get("gemelle") is not None and v.get("modello") is not None and v["gemelle"] <= v["modello"])
        centro = pm["med"] if usa_modello else med
        out.update(med=centro, lo80=min(pm["lo80"], centro), hi80=max(pm["hi80"], centro), modello=usa_modello)
        e_ = v.get("modello" if usa_modello else "gemelle")
        if e_ is not None:
            out["errore_storico"] = e_
            out["affidabilita"] = "alta" if e_ <= 2.5 else "media" if e_ <= 5 else "bassa"
        if v.get("copertura_80") is not None:
            out["copertura_80"] = v["copertura_80"]
    return out


# ---------------------------------------------------------------- curva "a questo ribasso vinci X volte su 100"
# Studio e verifica: tools/test_curva/ (LEGGIMI.md). Per ogni ribasso r: tra le gare gemelle (aggiudicate prima, pesate),
# quante volte r avrebbe battuto il vincente. Con esclusione automatica e almeno 5 offerte r vince solo se resta anche
# sotto la soglia: la distanza soglia-vincitore viene da 264 gare vere con soglia pubblicata e verificata. Le probabilità
# sono poi tarate sullo storico (gare mai viste): fuori campione scarto di 1-3 punti.
_CV = {}


def _curva_dati():
    if "d" not in _CV:
        try:
            _CV["d"] = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "indici", "curva_vittoria.json")))
        except Exception:
            _CV["d"] = None
    return _CV["d"]


def _interp(x, xs, ys):
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return 1.0 if ys is not None and xs[-1] == 1 and ys[-1] > 0.9 else ys[-1]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            t = (x - xs[i - 1]) / (xs[i] - xs[i - 1])
            return ys[i - 1] + t * (ys[i] - ys[i - 1])
    return ys[-1]


def _cdf(d, r):
    tot = sum(w for _, w, _ in d)
    return (sum(w for x, w, _ in d if x < r) + 0.5 * sum(w for x, w, _ in d if x == r)) / tot if tot else 0.0


def prob_vittoria(distrib, r, esclusione):
    """Probabilità (0-1) di vincere offrendo il ribasso r. esclusione: True se si applica l'esclusione automatica."""
    C = _curva_dati()
    if not C or not distrib:
        return None
    k = C["nodi"]
    if not esclusione:
        return _interp(_cdf(distrib, r), k, C["pit_tutte"])
    noti = [x for x in distrib if x[2]]
    d4 = [x for x in noti if x[2] < 5]
    d5 = [x for x in noti if x[2] >= 5]
    tn = sum(w for _, w, _ in noti) or 1.0
    p4 = sum(w for _, w, _ in d4) / tn
    a = _interp(_cdf(d4 if len(d4) >= 5 else distrib, r), k, C["pit_meno5"]) if d4 else 0.0
    b = 0.0
    if d5:
        t5 = sum(w for _, w, _ in d5)
        for wi, w, ni in d5:
            if r > wi:
                g = C["gap"]["1" if ni < 15 else "2" if ni < 50 else "3"]
                b += w / t5 * sum(1 for x in g if x > r - wi) / len(g)
        b = _interp(b, C["iso_x"], C["iso_y"])
    return p4 * a + (1 - p4) * b


def curva_vittoria(st, esclusione):
    """Righe per la scheda: [{"r": ribasso, "su100": volte su 100}], solo gare al prezzo più basso."""
    d = (st or {}).get("_distrib")
    if not d or st.get("crit") != "prezzo" or not _curva_dati():
        return None
    cw = [(x, w) for x, w, _ in d]
    livelli = sorted({_wq(cw, q) for q in (.1, .25, .5, .75, .9)} | ({round(st["med"], 2)} if st.get("med") is not None else set()))
    out = []
    for r in livelli:
        p = prob_vittoria(d, r, esclusione)
        if p is not None:
            out.append({"r": round(r, 2), "su100": max(0, min(100, round(100 * p)))})
    noti = [x for x in d if x[2]]
    tn = sum(w for _, w, _ in noti)
    pochi = round(100 * sum(w for _, w, n in noti if n < 5) / tn) if tn else None
    return {"righe": out, "meno5": pochi, "esclusione": esclusione}


def riassunto_curva(distrib, esclusione):
    """Fatti per la scheda prima che l'impresa metta il suo limite.
    Senza esclusione: ribasso con cui si vince 1 volta su 2 e 3 su 4. Con esclusione: fascia dove si vince più spesso."""
    if not distrib or not _curva_dati():
        return None
    xs = [x for x, _, _ in distrib]
    lo, hi = max(0.0, math.floor(min(xs) - 3)), min(60.0, math.ceil(max(xs) + 3))     # stessa griglia della pagina
    griglia = [round(lo + i * 0.05, 2) for i in range(int((hi - lo) / 0.05) + 1)]
    P = [prob_vittoria(distrib, r, esclusione) for r in griglia]
    if not esclusione:
        def primo(q):
            for r, p in zip(griglia, P):
                if p >= q:
                    return r
            return None
        return {"tipo": "senza", "r50": primo(0.5), "r75": primo(0.75), "r25": primo(0.25)}
    pm = max(P)
    if pm < 0.005:
        return {"tipo": "con", "pmax": 0}
    # il ribasso più basso che arriva al 95% del massimo (stessa regola del calcolo nella pagina): ribassare di più non
    # aumenta le vittorie in modo apprezzabile; la fascia continua finché si resta sopra quel livello
    a = next(k for k, p in enumerate(P) if p >= 0.95 * pm)
    b = a
    while b < len(P) - 1 and P[b + 1] >= 0.95 * pm:
        b += 1
    return {"tipo": "con", "pmax": round(100 * P[a]), "da": griglia[a], "a": griglia[b], "migliore": griglia[a]}


def dati_curva_js():
    """Tabelle per il calcolo nella pagina (stesso calcolo di prob_vittoria)."""
    C = _curva_dati()
    if not C:
        return None
    return {k: C[k] for k in ("nodi", "pit_tutte", "pit_meno5", "gap", "iso_x", "iso_y")}
