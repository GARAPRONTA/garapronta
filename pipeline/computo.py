"""Analisi del computo metrico estimativo letto dai documenti di gara.

Dal testo (formato PriMus e simili) ricava le voci: codice del prezzario, descrizione, unità, quantità, prezzo, importo.
Poi calcola: prezzario e anno usati, quota di nuovi prezzi (NP), lavorazioni che pesano di più, e, quando abbiamo
il prezzario regionale in vigore, la differenza tra i prezzi del progetto e quelli correnti.
"""
import re
from collections import Counter

NUM = r"\d{1,3}(?:[´'.’]\d{3})+(?:,\d+)?|\d+(?:,\d+)?"     # prima le migliaia col punto (1.286,21), poi i numeri semplici (1286,21)
SOMMANO = re.compile(r"SOMMANO\s*\.*\s*(?P<um>[^\d\s\-][^\s]{0,12}(?: {1,2}[^\d\s\-][^\s]{0,8}){0,2})?\s+(?P<n>(?:-?(?:" + NUM + r")\s+){1,4}-?(?:" + NUM + r"))\s*$", re.I)
INIZIO = re.compile(r"^\s{0,4}(\d{1,4}(?:\s*/\s*\d{1,4})?)\s{2,}(?=\S)")
CODICE = re.compile(r"^[A-Z0-9][A-Za-z0-9_.\-/]*$")
PREFISSO = re.compile(r"^([A-Z]{2,6})[_.\- ]?(\d{2})(?:[_.\-]|\b)")

REGIONI = {"SAR": "Sardegna", "LOM": "Lombardia", "TOS": "Toscana", "VEN": "Veneto", "VE": "Veneto", "ER": "Emilia-Romagna",
           "RER": "Emilia-Romagna", "EMR": "Emilia-Romagna", "FVG": "Friuli-Venezia Giulia", "FR": "Friuli-Venezia Giulia",
           "PIE": "Piemonte", "LIG": "Liguria", "LAZ": "Lazio", "MAR": "Marche", "UMB": "Umbria", "ABR": "Abruzzo",
           "MOL": "Molise", "CAM": "Campania", "PUG": "Puglia", "BAS": "Basilicata", "CAL": "Calabria", "SIC": "Sicilia",
           "VDA": "Valle d'Aosta", "TN": "Trento", "PAT": "Trento", "BZ": "Bolzano"}


def num(s):
    s = (s or "").replace("´", "").replace("'", "").replace("’", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") >= 1 and len(s.split(".")[-1]) == 3:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def totali_dichiarati(testo):
    """Totali che il computo scrive di sé: totale generale, "Parziale LAVORI A MISURA/CORPO", somma dei capitoli del riepilogo."""
    n = lambda x: num(x.replace("°", "´"))
    cand = set()
    for m in re.finditer(r"(?im)^\s*(?:T O T A L E|TOTALE(?: GENERALE| COMPLESSIVO| LAVORI)?|IMPORTO (?:COMPLESSIVO|TOTALE) (?:DEI )?LAVORI"
                         r"|Parziale LAVORI A (?:MISURA|CORPO)[^\d\n]*|Totale (?:SUPER |SUB )?CATEGORIE)\s*(?:euro|€)?\s*([\d´.°]+,\d\d)(?:\s+100,0+)?\s*$", testo):
        d = n(m.group(1))
        if d:
            cand.add(d)
    # "Totale A MISURA Euro 633.500,00" (Montesilvano): solo se il computo non scrive un totale generale, perché
    # altrimenti è un parziale e farebbe "tornare" un computo a cui mancano le voci a corpo
    if not cand:
        for m in re.finditer(r"(?im)^\s*(?:Totale (?:Lavori )?a (?:misura|corpo)|Importo Lavori)\s*(?:euro|€)?\s*([\d´.°]+,\d\d)\s*$", testo):
            d = n(m.group(1))
            if d:
                cand.add(d)
    cap = {}
    for m in re.finditer(r"(?m)^\s*(\d{1,3})\)\s*Totale\s+(\S[^\n]*?)\s+([\d´.]+,\d\d)\s*$", testo):
        cap[(m.group(1), m.group(2).strip())] = n(m.group(3)) or 0
    if cap:
        cand.add(round(sum(cap.values()), 2))
    return sorted(cand)


def _terna(numeri, perc=False):
    """Prima terna consecutiva quantità, prezzo, importo con quantità x prezzo = importo (per le percentuali: / 100)."""
    for k in range(len(numeri) - 2):
        q, p, i = numeri[k], numeri[k + 1], numeri[k + 2]
        if not (q and p):
            continue
        for d in ((1, 100) if perc else (1,)):
            if abs(q * p / d - i) <= max(0.05, 0.01 * abs(i)):
                return (q, p / d if d != 1 else p, i)
    return None


def _sommano_riserva(r):
    """Righe SOMMANO scritte in modo insolito ("1 m³", "100 kg", "m³ X km =", "mc/ 5km", "61°420,00", "€", "%"):
    le accetto SOLO se contengono una terna verificata quantità x prezzo = importo."""
    i = r.find("SOMMANO")
    if i < 0:
        return None
    coda = r[i + 7:].replace("°", "´").replace("€", " ")
    if not re.search(r"\d,\d{2,3}\s*%?\s*$", coda):
        return None
    pos = [(mm.start(), num(mm.group(0))) for mm in re.finditer(r"-?(?:" + NUM + r")", coda)]
    pos = [(a, b) for a, b in pos if b is not None]
    numeri = [b for _, b in pos]
    terna = _terna(numeri, perc="%" in coda)
    if not terna:
        return None
    k = next(j for j in range(len(numeri) - 2) if numeri[j] == terna[0] and numeri[j + 2] == terna[2])
    um = re.sub(r"[=\s]+$", "", coda[:pos[k][0]]).strip()[:20]
    return um, numeri, terna


def voci(testo):
    """Estrae le voci del computo: una per ogni riga 'SOMMANO'."""
    righe = testo.splitlines()
    # riga SOMMANO spezzata in due ("SOMMANO... mq x" / "cm   5´600,00  0,61  3´416,00"): la riunisco
    for k in range(len(righe) - 1):
        if "SOMMANO" in righe[k] and not re.search(r"\d,\d{2}", righe[k]) and re.search(r"\d,\d{2,3}\s*%?\s*$", righe[k + 1]):
            righe[k], righe[k + 1] = righe[k].rstrip() + " " + righe[k + 1].strip(), ""
    # computi con la riga "Totale <unità>  quantità  prezzo  [% manodopera]  importo" al posto di "SOMMANO"
    # (Comune di Montesilvano/Pescara BE22974F05, 8/12/2026: "Totale mc   26,80   7,32   27,19   196,18")
    for k, r in enumerate(righe):
        mt = TOTALE_UM.match(r)
        if mt and "SOMMANO" not in r:
            n = [num(x) for x in re.findall(r"-?(?:" + NUM + r")", mt.group("n"))]
            # l'ultimo numero è l'importo; quantità (la prima che torna) x prezzo = importo. Gli altri numeri sono
            # incidenza % della manodopera o colonne vuote e si tolgono. Se nessuna coppia torna, la riga non è una voce.
            if None in n or len(n) < 3:
                continue
            coppia = next(((a, b) for a in range(len(n) - 1) for b in range(a + 1, len(n) - 1)
                           if n[a] and n[b] and abs(n[a] * n[b] - n[-1]) <= max(0.05, 0.001 * abs(n[-1]))), None)
            if coppia:
                n = [n[coppia[0]], n[coppia[1]], n[-1]]
                righe[k] = f"SOMMANO {mt.group('um')}   " + "   ".join(f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") for x in n)
    out, blocco = [], []
    for r in righe:
        m = SOMMANO.search(r)
        riserva = None if m else _sommano_riserva(r)
        if not m and not riserva:
            blocco.append(r)
            continue
        if riserva:
            um_riga, numeri, terna = riserva
        else:
            um_riga = (m.group("um") or "").strip()
            numeri = [num(x) for x in re.findall(r"-?(?:" + NUM + r")", m.group("n"))]
            numeri = [x for x in numeri if x is not None]
            if len(numeri) < 2:
                blocco = []
                continue
            # la riga SOMMANO può avere dopo l'importo anche l'incidenza % o la manodopera: cerco la terna in cui
            # quantità x prezzo = importo, invece di prendere sempre gli ultimi tre numeri
            terna = _terna(numeri, perc="%" in r)
        if terna:
            qta, prezzo, imp = terna
        else:
            qta, prezzo, imp = (numeri[-3], numeri[-2], numeri[-1]) if len(numeri) >= 3 else (numeri[0], None, numeri[-1])
        # codice: frammenti all'inizio delle righe dopo il numero d'ordine
        cod, descr, dentro, ultimo_cod = "", [], False, False
        for b in blocco[-4000:]:   # voci lunghe (Montesilvano: acciaio e casseforme su più di 10 pagine)
            t = b.split()
            m0 = INIZIO.match(b)
            # una riga che inizia con poche cifre subito dopo un pezzo di codice è la coda del codice, non una nuova voce
            if m0 and ultimo_cod and "/" not in m0.group(1) and len(t[0]) <= 3:
                m0 = None
            if m0:
                cod, descr, dentro, ultimo_cod = "", [], True, False
                descr.append(INIZIO.sub("", b, count=0).strip()[:200])
                continue
            if not dentro:
                continue
            if t and not b[:1].isspace() and CODICE.match(t[0]) and (any(ch.isdigit() for ch in t[0]) or "NP" in t[0].upper()):
                cod += t[0]
                descr.append(" ".join(t[1:]))
                ultimo_cod = True
            else:
                descr.append(b.strip())
                if b.strip():
                    ultimo_cod = False
        d = re.sub(r"\s+", " ", " ".join(x for x in descr if x)).strip()
        d = re.sub(r"^\d{1,4}(\s*/\s*\d{1,4})?\s+", "", d)
        d = re.sub(r"(\s+[\d.,]+)+$", "", d)      # code di misure finite in coda alla descrizione
        out.append({"cod": cod, "descr": d[:500], "um": um_riga, "qta": qta, "prezzo": prezzo, "imp": imp})
        blocco = []
    # scarta righe senza importo plausibile
    out = [v for v in out if v["imp"] and (v["imp"] > 0 or (v["prezzo"] is not None and v["prezzo"] < 0 and v["qta"]
                                                    and abs(v["qta"] * v["prezzo"] - v["imp"]) <= 0.05))]   # anche detrazioni/arrotondamenti
    for v in out:       # "1 m²" (prezzario Lombardia 2026) è un'unità: si scrive "m²"
        v["um"] = re.sub(r"^1\s+(?=\D)", "", str(v.get("um") or ""))
    # la lettura a tabella solo per i fogli di calcolo: sui PDF di PriMus scambierebbe le righe di misura per voci
    return out if len(out) >= 3 or not testo.startswith(FOGLIO) else (voci_tabella(testo) or out)


FOGLIO = "[[foglio di calcolo]]"
TOTALE_UM = re.compile(r"^\s{10,}Totale\s+(?P<um>(?!euro\b)[^\d\s][^\s]{0,11}(?: (?!euro\b)[^\d\s][^\s]{0,9}){0,2})\s+(?P<n>(?:-?(?:" + NUM + r")\s+){2,6}-?(?:" + NUM + r"))\s*$", re.I)
UM_RE = re.compile(r"^(?:m[23²³]?|mq|mc|ml|kg|q\.?li|t|n\.?|nr\.?|cad\.?|corpo|a\.?c\.?|h|ore|ora|lt|l|km|cm|dm|giorn\w*|mese|mesi|%|ha)$", re.I)
NUM_RE = re.compile(r"^-?(?:" + NUM + r")$")
COD_RE = re.compile(r"^[A-Z0-9][A-Za-z0-9_.\-/]*\d[A-Za-z0-9_.\-/]*$")
FINE_IMPORTO = re.compile(r"\d,\d{2}\s*$")


def voci_tabella(testo):
    """Computi in tabella (Excel, PDF esportati da fogli di calcolo, programmi senza "SOMMANO"): una riga per voce con
    unità, quantità, prezzo e importo. Tengo la riga solo se quantità x prezzo = importo (scarto dell'1%), così non
    scambio per voci le righe di riepilogo o di misura. Lettura a token dalla fine della riga: veloce anche sui testi enormi."""
    out = []
    for r in testo.splitlines():
        if len(r) > 400 or not FINE_IMPORTO.search(r):
            continue
        t = r.split()
        if len(t) < 5 or not (NUM_RE.match(t[-1]) and NUM_RE.match(t[-2]) and NUM_RE.match(t[-3]) and UM_RE.match(t[-4])):
            continue
        q, p, i = num(t[-3]), num(t[-2]), num(t[-1])
        if not (q and p and i) or abs(q * p - i) > max(0.02, 0.01 * i):
            continue
        resto = t[:-4]
        if resto and re.fullmatch(r"\d{1,4}", resto[0]):          # numero d'ordine
            resto = resto[1:]
        cod = resto[0] if resto and COD_RE.match(resto[0]) else ""
        descr = " ".join(resto[1:] if cod else resto)
        if len(descr) < 4 or re.match(r"sommano|totale|a riportare|riporto", descr, re.I):
            continue
        out.append({"cod": cod, "descr": descr[:500], "um": t[-4], "qta": q, "prezzo": p, "imp": i})
    return out if len(out) >= 5 else []


def prezzario_di(cod):
    m = PREFISSO.match(cod or "")
    if not m:
        return None
    sig, anno = m.group(1), int(m.group(2))
    reg = next((v for k, v in REGIONI.items() if sig.startswith(k)), None)
    return {"sigla": sig + m.group(2), "regione": reg, "anno": 2000 + anno} if reg and 10 <= anno <= 40 else None


def nuovo_prezzo(cod):
    c = (cod or "").upper()
    return bool(re.search(r"(^|[._\-])N\.?P\.?(\d|[._\-]|$)|^NP|AN\.?P", c))


_PREZZARI = {}


def prezzario_corrente(regione):
    """Indice del prezzario regionale in vigore (indici/prezzari/<Regione>.json.gz), se l'abbiamo."""
    if regione not in _PREZZARI:
        import gzip, json, os
        f = os.path.join("indici", "prezzari", f"{regione}.json.gz")
        try:
            _PREZZARI[regione] = json.load(gzip.open(f, "rt"))["voci"] if os.path.exists(f) else None
        except Exception:
            _PREZZARI[regione] = None
    return _PREZZARI[regione]


def chiavi(cod):
    """Possibili forme del codice nel prezzario: senza prefisso regione/anno, con e senza separatori finali."""
    c = (cod or "").upper().replace(" ", "")
    out = [c]
    m = re.match(r"^[A-Z]{2,6}[_.\-]?\d{2,3}[_.\-](.+)$", c)
    if m:
        out.append(m.group(1))
    for x in list(out):
        out.append(x.rstrip(".-_"))
    out += [norm_cod(x) for x in list(out)]
    return list(dict.fromkeys(out))


def norm_cod(c):
    """Toglie gli zeri iniziali nei pezzi numerici: U.008.010.240.A (2025) == U.08.10.240.A (2026)."""
    return ".".join(str(int(x)) if x.isdigit() else x for x in re.split(r"[._\-/]", (c or "").upper()) if x)


def chiave_voce(v, P):
    """Codice della voce nel prezzario. Se il computo spezza il codice e la lettera finale finisce nella descrizione
    ("ABR25_E.03.10.20." + "Classe resistenza 25/30 a -FONDAZIONI", Montesilvano BE22974F05), provo le varianti
    con la lettera e tengo quella la cui descrizione nel prezzario è l'inizio della descrizione del computo."""
    k = next((k for k in chiavi(v["cod"]) if k in P), None)
    if k or not v.get("cod"):
        return k
    d = re.sub(r"\s+", " ", (v.get("descr") or "")).lower()
    m = re.search(r"\s([a-z])\s*-", d[:160])
    lettere = ([m.group(1).upper()] if m else []) + list("ABCDEFGH")
    for base in dict.fromkeys(x.rstrip(".-_") for x in chiavi(v["cod"])):
        for L in lettere:
            for kk in (f"{base}.{L}", norm_cod(f"{base}.{L}")):
                if kk in P:
                    pd = re.sub(r"\s+", " ", str(P[kk][2] if len(P[kk]) > 2 else "")).lower()[:40]
                    if pd and d.startswith(pd[:max(12, min(len(pd), 30))]):
                        return kk
    return None


_NORM = {}


def confronto(vs, regione):
    """Prezzi del progetto contro il prezzario in vigore, sulle voci con lo stesso codice."""
    P0 = prezzario_corrente(regione) if regione else None
    if not P0:
        return None
    if regione not in _NORM:
        _NORM[regione] = {**{norm_cod(k): v for k, v in P0.items()}, **P0}
    P = _NORM[regione]
    tot_prog = tot_corr = imp = 0.0
    n = 0
    for v in vs:
        if not v.get("prezzo") or not v.get("qta"):
            continue
        k = chiave_voce(v, P)
        if not k:
            continue
        pc = P[k][0]
        if not pc or not (0.2 < v["prezzo"] / pc < 5):
            continue
        tot_prog += v["prezzo"] * v["qta"]
        tot_corr += pc * v["qta"]
        imp += v["imp"]
        n += 1
    if n < 3 or not tot_corr:
        return None
    return {"voci": n, "diff": round((tot_prog - tot_corr) / tot_corr * 100, 1), "importo": round(imp, 2)}


_TOKEN = {}
_STOP = {"della", "delle", "degli", "dello", "nella", "nelle", "sulla", "compreso", "compresa", "compresi", "ogni", "altro",
         "opera", "opere", "fornitura", "posa", "lavori", "tipo", "secondo", "dimensioni", "spessore", "quanto", "fino",
         "materiale", "materiali", "eseguito", "eseguita", "realizzato", "realizzata", "mediante", "anche", "come"}


def _tok(t):
    t = (t or "").lower()
    parole = {w[:6] for w in re.findall(r"[a-zà-ù]{4,}", t) if w not in _STOP}
    # misure e classi: "sp. 140 mm", "Ø 32", "C25/30", "B450C", "10 cm", "DN 110" -> token "#..."
    misure = {"#" + re.sub(r"[\s.,]", "", m) for m in re.findall(
        r"\b(\d{1,4}(?:[.,]\d{1,2})?\s?(?:mm|cm|kw|kn|mpa|dn)|[øφ]\s?\d{1,4}|c\d{2}/\d{2}|b450[ac]|dn\s?\d{2,4}|s\d{3})\b", t)}
    return parole | misure


def _um(u):
    u = (u or "").lower().replace("²", "2").replace("³", "3").replace(".", "").strip()
    return {"mq": "m2", "mc": "m3", "ml": "m", "cadauno": "cad", "n": "cad", "nr": "cad", "ore": "ora", "h": "ora"}.get(u, u)


def simili(regione, descr, um, n=3, soglia=0.22):
    """Le n voci del prezzario in vigore più simili per descrizione, misure e unità di misura."""
    P = prezzario_corrente(regione)
    if not P:
        return []
    simile(regione, "", "")          # costruisce l'indice
    q, uq = _tok(descr), _um(um)
    if len(q) < 3:
        return []
    cand = []
    for k, pr, u, toks, d in _TOKEN.get(regione, []):
        if u != uq or not toks:
            continue
        comuni = q & toks
        if len(comuni) < 2:
            continue
        sc = len(comuni) / len(q | toks)
        sc += 0.08 * sum(1 for x in comuni if x.startswith("#"))      # le misure uguali pesano di più
        if sc >= soglia:
            cand.append((min(sc, 1.0), k, pr, d))
    cand.sort(key=lambda x: -x[0])
    return [{"cod": k, "prezzo": pr, "descr": d, "sim": round(sc, 2)} for sc, k, pr, d in cand[:n]]


def simile(regione, descr, um):
    """Voce del prezzario in vigore più simile per descrizione e unità di misura."""
    P = prezzario_corrente(regione)
    if not P:
        return None
    if regione not in _TOKEN:
        visti, idx = set(), []
        for k, v in P.items():
            key = (v[0], v[2])
            if key in visti:
                continue
            visti.add(key)
            idx.append((k, v[0], _um(v[1]), _tok(v[2]), v[2]))
        _TOKEN[regione] = idx
    if not descr:
        return None
    q, uq = _tok(descr), _um(um)
    if len(q) < 3:
        return None
    best, bs = None, 0.0
    for k, pr, u, toks, d in _TOKEN[regione]:
        if u != uq or not toks:
            continue
        sc = len(q & toks) / len(q | toks)
        if sc > bs:
            best, bs = (k, pr, d), sc
    return {"cod": best[0], "prezzo": best[1], "descr": best[2], "sim": round(bs, 2)} if best and bs >= 0.45 else None


def controllo_np(vs, regione):
    """Nuovi prezzi confrontati con la voce più simile del prezzario: segnala quelli molto più bassi o più alti."""
    out = []
    np_ = sorted([v for v in vs if nuovo_prezzo(v["cod"]) and v.get("prezzo")], key=lambda v: -v["imp"])[:12]
    for v in np_:
        s = simile(regione, v["descr"], v["um"])
        if not s or not s["prezzo"]:
            continue
        r = v["prezzo"] / s["prezzo"]
        if r < 0.85 or r > 1.25:
            out.append({"descr": v["descr"], "cod": v["cod"], "um": v["um"], "prezzo": v["prezzo"], "imp": v["imp"],
                        "simile": s["descr"], "simile_cod": s["cod"], "simile_prezzo": s["prezzo"], "rapporto": round(r, 2)})
    return out[:5]


def aggiorna(vs, regione):
    """Ogni voce del computo col prezzo del prezzario in vigore: stesso codice se c'è, altrimenti la voce più simile.
    Restituisce l'elenco completo e i totali a prezzi di oggi."""
    P0 = prezzario_corrente(regione) if regione else None
    if regione and P0 and regione not in _NORM:
        _NORM[regione] = {**{norm_cod(k): v for k, v in P0.items()}, **P0}
    P = _NORM.get(regione) or {}
    elenco, tot, tot_agg, coperto = [], 0.0, 0.0, 0.0
    for i, v in enumerate(vs, 1):
        r = {"n": i, "cod": v["cod"], "descr": v["descr"], "um": v["um"], "qta": v.get("qta") or 0,
             "prezzo": v.get("prezzo") or 0, "imp": round(v["imp"], 2), "np": bool(nuovo_prezzo(v["cod"])),
             "p_oggi": None, "fonte": None, "simili": []}
        # l'importo è il dato più affidabile (la somma torna con la gara): se quantità × prezzo non torna,
        # la quantità è stata letta male (es. separatore delle migliaia) e la ricavo da importo / prezzo
        if r["prezzo"] and (not r["qta"] or abs(r["qta"] * r["prezzo"] - r["imp"]) > max(1.0, 0.01 * r["imp"])):
            r["qta"] = round(r["imp"] / r["prezzo"], 3)
        k = chiave_voce(v, P) if P else None
        if k and P[k][0] and r["prezzo"]:
            # stesso codice ma prezzo molto diverso: controllo che sia davvero la stessa voce (descrizioni simili)
            if not (0.6 < r["prezzo"] / P[k][0] < 1.6):
                pd = _tok(P[k][2] if len(P[k]) > 2 else "")
                q = _tok(v["descr"])
                if not pd or len(q & pd) / max(1, len(q | pd)) < 0.35:
                    k = None
        if r["um"] == "%" or not r["prezzo"]:
            k = None
        if k and P[k][0]:
            r["p_oggi"], r["fonte"], r["cod_oggi"] = P[k][0], "codice", k
            if not (0.6 < r["prezzo"] / P[k][0] < 1.6):
                r["verifica"] = True      # stesso codice, prezzo molto diverso: forse una variante; non entra nel totale
        elif P0 and r["um"] != "%":
            sim = simili(regione, v["descr"], v["um"])
            r["simili"] = sim
            if sim and sim[0]["sim"] >= 0.5 and sim[0]["prezzo"] and (not r["prezzo"] or 0.2 < r["prezzo"] / sim[0]["prezzo"] < 5):
                r["p_oggi"], r["fonte"], r["cod_oggi"] = sim[0]["prezzo"], "simile", sim[0]["cod"]
        if r["p_oggi"] and r["prezzo"]:
            r["diff"] = round((r["prezzo"] - r["p_oggi"]) / r["p_oggi"] * 100, 1)
            r["imp_oggi"] = r["imp"] if r.get("verifica") else round(r["imp"] * r["p_oggi"] / r["prezzo"], 2)
            # margine lordo della voce senza ribasso: prezzo del progetto contro il costo vivo stimato (prezzario / 1,265)
            r["margine"] = round((r["prezzo"] / (r["p_oggi"] / 1.265) - 1) * 100)
            coperto += r["imp"]
        else:
            r["imp_oggi"] = r["imp"]
        tot += r["imp"]
        tot_agg += r["imp_oggi"]
        elenco.append(r)
    return {"elenco": elenco, "totale": round(tot, 2), "totale_oggi": round(tot_agg, 2),
            "diff": round((tot - tot_agg) / tot_agg * 100, 1) if tot_agg else None,
            "coperto": round(coperto / tot * 100) if tot else 0}


def analisi(testo, anno_corrente=2026):
    vs = voci(testo)
    if len(vs) < 3:
        return None
    tot = sum(v["imp"] for v in vs)
    ed = Counter()
    for v in vs:
        p = prezzario_di(v["cod"])
        if p:
            ed[(p["regione"], p["anno"])] += v["imp"]
    np_imp = sum(v["imp"] for v in vs if nuovo_prezzo(v["cod"]))
    top = sorted(vs, key=lambda v: -v["imp"])[:6]
    prez = [{"regione": r, "anno": a, "quota": round(i / tot * 100)} for (r, a), i in ed.most_common(3)]
    vecchio = [p for p in prez if p["anno"] < anno_corrente and p["quota"] >= 20]
    return {
        "voci": len(vs), "totale": round(tot, 2),
        "prezzari": prez,
        "np_quota": round(np_imp / tot * 100) if tot else 0,
        "top": [{"descr": v["descr"], "cod": v["cod"], "um": v["um"], "qta": v["qta"], "prezzo": v["prezzo"],
                 "imp": round(v["imp"], 2), "quota": round(v["imp"] / tot * 100, 1)} for v in top],
        "top3_quota": round(sum(v["imp"] for v in top[:3]) / tot * 100) if tot else 0,
        "prezzi_vecchi": vecchio,
        "confronto": confronto(vs, prez[0]["regione"] if prez else None),
        "np_check": controllo_np(vs, prez[0]["regione"]) if prez else [],
        "aggiornato": aggiorna(vs, prez[0]["regione"] if prez else None),
    }


if __name__ == "__main__":
    import gzip, json, sys
    for f in sys.argv[1:]:
        for d in json.load(gzip.open(f, "rt")):
            if d.get("testo"):
                a = analisi(d["testo"])
                print(d["nome"], json.dumps(a, ensure_ascii=False, indent=1)[:2500] if a else "nessuna voce")
