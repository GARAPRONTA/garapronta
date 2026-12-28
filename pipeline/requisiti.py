"""Requisiti, date e tempi letti dai documenti di gara (disciplinare, bando, lettera d'invito, capitolato).

Solo regole sul testo: niente intelligenza artificiale, niente cifre inventate. Se un dato non si trova, resta None
e la scheda non lo mostra. Ogni dato porta con sé la frase da cui viene (per il controllo).
"""
import re
from datetime import datetime

MESI = {m: i + 1 for i, m in enumerate(["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
                                         "settembre", "ottobre", "novembre", "dicembre"])}
MESI.update({k[:3]: v for k, v in list(MESI.items())})
DOC_OK = ("disciplinare", "bando", "lettera", "invito", "avviso", "capitolato", "schema_contratto", "contratto")

_DATA = re.compile(r"\b(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(20\d{2})\b"
                   r"|\b(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre"
                   r"|gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)\.?\s+(20\d{2})\b", re.I)
_ORA = re.compile(r"\b(?:ore|h\.?)\s*(\d{1,2})[:.,](\d{2})", re.I)


def pulisci(t):
    t = re.sub(r"[.…_\-]{5,}\s*\d{0,3}", " ", t or "")        # puntini degli indici
    return re.sub(r"\s+", " ", t)


def frasi(t):
    return [f.strip() for f in re.split(r"(?<=[.;:])\s+(?=[A-ZÀ-Ü0-9•✓\-])", t) if len(f.strip()) > 15]


def data_in(s):
    """Prima data della frase (con l'ora se c'è subito dopo)."""
    m = _DATA.search(s)
    if not m:
        return None
    try:
        if m.group(1):
            g, me, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            g, me, a = int(m.group(4)), MESI[m.group(5).lower()[:3] if len(m.group(5)) <= 4 else m.group(5).lower()], int(m.group(6))
        o = _ORA.search(s[m.end():m.end() + 30])
        return datetime(a, me, g, int(o.group(1)) if o else 0, int(o.group(2)) if o else 0)
    except (ValueError, KeyError):
        return None


def _testo(testi):
    """Testo dei documenti amministrativi, in ordine di importanza (disciplinare prima)."""
    docs = [d for d in testi if any(k in (d.get("tipo") or "").lower() for k in DOC_OK)] or testi[:3]
    return [(d.get("nome") or "", pulisci(d.get("testo") or "")) for d in docs if d.get("testo")]


# ---------------------------------------------------------------- categorie SOA
_CAT = re.compile(r"\b(O[GS])\s?-?\s?(\d{1,2})(?:\s?-?\s?([AB])\b)?(?![\d,.])")
_EUR = re.compile(r"(?:€|euro|eur\.?)\s*([\d.]{1,11},\d{2})|([\d.]{5,11},\d{2})\s*(?:€|euro)", re.I)
_CL = re.compile(r"(?<![\w'’])(VIII|VII|VI|IV\s?-?\s?bis|IV|V|III\s?-?\s?bis|III|II|I)(?![\w'’])")


def _cod(m):
    return f"{m.group(1).upper()} {int(m.group(2))}" + (f"-{m.group(3).upper()}" if m.group(3) else "")


def _euro(s):
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _k(c):
    return (c or "").replace(" ", "").upper()


def categorie(docs, valore=None, anac=None):
    """Importi per categoria dalla tabella delle lavorazioni, SOLO per le categorie dell'avviso ANAC e solo se tornano:
    la somma deve stare tra l'85% e il 110% dell'importo della gara. La prevalente è per legge quella di importo più alto.
    Restituisce [{'cat','importo','ruolo'}] oppure [] se la tabella non è affidabile."""
    anac = [c for c in (anac or []) if re.match(r"^O[GS]", _k(c))]
    if not anac or not valore:
        return []
    ammessi = {_k(c): c for c in anac}
    for _, t in docs:
        trovate = {}
        ms = list(_CAT.finditer(t))
        for i, m in enumerate(ms):
            c = _k(_cod(m))
            if c not in ammessi or c in trovate:
                continue
            fine = min(ms[i + 1].start() if i + 1 < len(ms) else len(t), m.end() + 240)
            e = _EUR.search(t[m.end():fine])
            imp = _euro(e.group(1) or e.group(2)) if e else None
            if imp and 1000 <= imp <= valore * 1.02:
                trovate[c] = imp
        if not trovate:
            continue
        somma = sum(trovate.values())
        if len(trovate) == len(ammessi) and 0.85 * valore <= somma <= 1.10 * valore:
            out = sorted(({"cat": ammessi[c], "importo": round(v, 2)} for c, v in trovate.items()), key=lambda x: -x["importo"])
            for j, x in enumerate(out):
                x["ruolo"] = "prevalente" if j == 0 else "scorporabile"
            return out
    return _tabella_giusta(docs, valore, ammessi)


_NUM = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+,\d{2})(?!\d)")


def _tabella_giusta(docs, valore, ammessi):
    """Quando la prima tabella non torna: bandi a lotti (ogni lotto ha la sua) e concessioni (l'importo della gara è il valore della
    concessione, non quello dei lavori). Si scorrono tutte le tabelle e se ne accetta una SOLO se le categorie ci sono tutte e la somma è
    l'importo della gara (97-101%), oppure è un totale scritto cifra per cifra negli stessi documenti (non se è
    una cifra tonda: potrebbe comparire per caso). Se due tabelle diverse tornano, nessuna."""
    if len(ammessi) < 2:
        return []
    numeri = {x for _, t in docs for x in _NUM.findall(t)}
    buone = {}
    for _, t in docs:
        t = re.sub(r"(O[GS]\s?\d{1,2})\s-\s?([AB])\b", r"\1-\2", t)
        ms, riga = list(_CAT.finditer(t)), []
        for i, m in enumerate(ms):
            fine = min(ms[i + 1].start() if i + 1 < len(ms) else len(t), m.end() + 260)
            e = _NUM.search(t[m.end():fine])
            riga.append((_k(_cod(m)), _euro(e.group(1)) if e else None, m.start()))
        for i in range(len(riga)):
            tav = {}
            for c, imp, pos in riga[i:i + 40]:
                if pos - riga[i][2] > 9000 or c in tav:
                    break
                if imp and c in ammessi:
                    tav[c] = imp
                if len(tav) == len(ammessi):
                    break
            if len(tav) != len(ammessi):
                continue
            s = sum(tav.values())
            scritta = f"{s:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
            if s <= valore * 1.01 and (s >= valore * .97 or (s >= valore * .5 and round(s) % 5000 and scritta in numeri)):
                buone[tuple(sorted(tav.items()))] = tav
    if len(buone) != 1:
        return []
    tav = next(iter(buone.values()))
    out = sorted(({"cat": ammessi[c], "importo": round(v, 2)} for c, v in tav.items()), key=lambda x: -x["importo"])
    for j, x in enumerate(out):
        x["ruolo"] = "prevalente" if j == 0 else "scorporabile"
    return out


# ---------------------------------------------------------------- frasi con parole chiave
def _cerca(docs, chiave, esclusi=None, n=12):
    out = []
    for nome, t in docs:
        for f in frasi(t):
            if re.search(chiave, f, re.I) and not (esclusi and re.search(esclusi, f, re.I)):
                out.append((nome, f))
                if len(out) >= n:
                    return out
    return out


def sopralluogo(docs):
    fr = _cerca(docs, r"sopralluog", n=20)
    obb = None
    frase = None
    for _, f in fr:
        if re.search(r"non\s+(?:è|e'|risulta|sarà)?\s*(?:previsto\s+(?:come\s+)?)?obbligator|facoltativ|non\s+è\s+previsto", f, re.I):
            obb, frase = False, f
            break
        if re.search(r"obbligator", f, re.I):
            obb, frase = True, f
            break
    termine = None
    if obb:
        for _, f in fr:
            if re.search(r"entro|fino al|non oltre|richiest|prenot", f, re.I):
                d = data_in(f)
                if d:
                    termine = d
                    break
    return {"obbligatorio": obb, "termine": termine, "frase": frase} if obb is not None else None


def chiarimenti(docs):
    for _, f in _cerca(docs, r"chiariment|quesit", n=30):
        if re.search(r"entro|non oltre|fino a", f, re.I):
            d = data_in(f)
            if d:
                return {"termine": d, "frase": f}
            g = re.search(r"(\d{1,2})\s*(?:\(\w+\)\s*)?giorni\s+(?:naturali\s+)?(?:e\s+consecutivi\s+)?(?:prima|antecedenti)", f, re.I)
            if g:
                return {"giorni_prima": int(g.group(1)), "frase": f}
    return None


def apertura(docs):
    for _, f in _cerca(docs, r"apertura|prima seduta|seduta pubblica", n=30):
        d = data_in(f)
        if d and d.year >= 2025:
            return {"data": d, "frase": f}
    return None


# parole che, scritte subito prima del numero, dicono che non è il tempo dei lavori (soglia per la risoluzione, collaudo, CUIR, proroghe)
_NON_DURATA = re.compile(r"tempo\s+minimo|superior\w*\s+ad?\b|incrementat|sospension|congruo\s+termine|sanatoria|collaud|certificat|dalla\s+redazione|"
                         r"consegna\s+del\s+progetto|redazione\s+del|progettazione|start-?\s?up|riserv[ae]\b|attestat|regolare\s+esecuzione|SPoC|"
                         r"sede\s+operativa|programma\s+esecutivo|cronoprogramma\s+entro|modello\s+informativo|\bpGI\b|difett|contestazion", re.I)
_NON_DURATA_FRASE = re.compile(r"start-?\s?up|le\s+riserve|\bSPoC\b|attestato\s+di\s+regolare|\bpGI\b|formulare\s+riserv|finestra\s+temporale|programmazione\s+delle\s+fasi|(?:fissat\w|stabilit\w)\s+per\s+la\s+prima\s+fase", re.I)
_N_GIORNI = re.compile(r"(?:(\d{1,4}|\d\.\d{3})\s*(?:\([^)]{2,45}\)\s*)?giorni\s+(?:\([^)]{2,45}\)\s*)?(?:naturali|solari|consecutivi)|"
                       r"giorni\s+(?:n\.?\s*)?(\d{2,4}|\d\.\d{3})\s*(?:\([^)]{2,45}\)\s*)?,?\s*(?:giorni\s+)?(?:naturali|solari|consecutivi))", re.I)
_TEMPO_LAVORI = re.compile(r"tempo\s+(?:utile|di\s+esecuzione|contrattuale)|termine\s+(?:utile\s+)?(?:per\s+(?:l['’]\s*)?(?:ultima|esecuzion|dare)|di\s+(?:ultimazione|esecuzione))|"
                           r"ultimazione\s+dei\s+lavori|ultimare\s+(?:tutti\s+)?i\s+lavori|lavori\s+[^.;]{0,60}(?:completati|ultimati|eseguiti)|durata\s+(?:complessiva\s+)?(?:dei\s+lavori|dell['’]\s*appalto|è\s+di)", re.I)


def _giorni_validi(f):
    """Tempi in giorni di una frase, tolti quelli che non sono il tempo dei lavori (progettazione, riserve, avvio, collaudo...)."""
    for m in _N_GIORNI.finditer(f):
        n = int((m.group(1) or m.group(2)).replace(".", ""))
        prima = f[max(0, m.start() - 90):m.start()]
        prima = re.split(r"(?<=[a-zà])\.\s+(?=[A-Z])", prima)[-1]                 # solo la frase del numero
        if 10 <= n <= 2000 and not _NON_DURATA.search(prima) \
                and not re.match(r"[^.]{0,40}(?:dalla\s+redazione|per\s+la\s+redazione)", f[m.end():m.end() + 90], re.I):
            yield n, prima


def durata(docs):
    # accordi e contratti quadro: conta la durata del contratto, non i termini dei singoli ordini
    for _, f in _cerca(docs, r"durata\s+(?:massima\s+)?del(?:l[ao'’])?\s*(?:presente\s+)?(?:contratto|accordo)\s+quadro|(?:contratto|accordo)\s+quadro\s+(?:ha|avrà)\s+(?:(?:una|la)\s+)?durata", n=20):
        m = re.search(r"(?:durata\s+[^.]{0,30}quadro[^.]{0,120}?|quadro\s+(?:ha|avrà)\s+(?:(?:una|la)\s+)?durata\s+(?:massima\s+|complessiva\s+)?(?:di|pari\s+a)\s+)\b(\d{1,2})\s*(?:\([^)]{2,20}\)\s*)?(mesi|anni)", f, re.I)
        if m:
            mesi = int(m.group(1)) * (12 if m.group(2).lower() == "anni" else 1)
            if 3 <= mesi <= 96:
                return {"giorni": mesi * 30, "mesi": mesi, "quadro": "accordo quadro" if re.search(r"accordo\s+quadro", f, re.I) else "contratto quadro", "frase": f}
    frasi = [f for _, f in _cerca(docs, r"giorni\s+(?:\([^)]{2,45}\)\s*)?(?:n\.?\s*)?(?:naturali|solari|\d{2,4}\s*(?:\([^)]{2,45}\)\s*)?,?\s*(?:giorni\s+)?(?:naturali|solari|consecutivi))", n=60)
             if not re.search(r"offert|ricezion|garanzia|polizza|pagament|validit", f, re.I) and not _NON_DURATA_FRASE.search(f)]
    for f in frasi:                      # prima le frasi che parlano proprio del tempo dei lavori
        for n, prima in _giorni_validi(f):
            if _TEMPO_LAVORI.search(prima):
                if re.search(r"per\s+le\s+opere\s", prima, re.I):         # tempi distinti per parti d'opera: vale il più lungo
                    n = max(x for x, _ in _giorni_validi(f))
                return {"giorni": n, "frase": f}
    for f in frasi:
        if re.search(r"durata|ultimazion|esecuzion|tempo utile|termine", f, re.I):
            for n, _ in _giorni_validi(f):
                return {"giorni": n, "frase": f}
    for _, f in _cerca(docs, r"durata", n=20):
        m = re.search(r"durata\s+(?:dei\s+lavori|dell.esecuzione(?:\s+dei\s+lavori)?|dell.appalto|del\s+contratto|contrattuale)[^.]{0,60}?(\d{1,2})\s*(?:\(\w+\)\s*)?mesi", f, re.I)
        if m:
            return {"giorni": int(m.group(1)) * 30, "mesi": int(m.group(1)), "frase": f}
    return None


def penale(docs):
    for _, f in _cerca(docs, r"penal", n=40):
        m = re.search(r"(\d(?:[,.]\d{1,2})?)\s*(?:per\s*mille|‰|o/oo|%o)", f, re.I)
        if m and re.search(r"ritard|giorno|giornalier", f, re.I):
            v = float(m.group(1).replace(",", "."))
            if 0.2 <= v <= 1.5:
                return {"per_mille": v, "frase": f}
    return None


def anticipazione(docs):
    for _, f in _cerca(docs, r"anticipazion", n=30):
        if re.search(r"non\s+(?:è|e'|sarà)?\s*(?:prevista|corrisposta|dovuta)", f, re.I):
            return {"perc": 0, "frase": f}
        m = re.search(r"(\d{1,2}(?:[,.]\d)?)\s*(?:%|per\s*cento)", f, re.I)
        if m and not re.search(r"revision|variazion|cinque per cento|tre per cento", f[:m.end()], re.I):
            v = float(m.group(1).replace(",", "."))
            if 10 <= v <= 40:
                return {"perc": v, "frase": f}
    return None


def esclusione_automatica(docs):
    for _, f in _cerca(docs, r"esclusione automatica", n=30):
        if re.search(r"articol[oi]\s*9[45]|cause di esclusione", f, re.I) and not re.search(r"offert", f, re.I):
            continue
        if re.search(r"non\s+(?:si\s+)?(?:procede|applica|opera|prevede|è\s+prevista|trova)", f, re.I):
            return {"si": False, "frase": f}
        if re.search(r"offert[ae]\s+anomal|soglia di anomalia|ribass", f, re.I):
            m = re.search(r"metodo\s*[\"“”']?\s*([ABC])\b", f)
            return {"si": True, "metodo": m.group(1) if m else None, "frase": f}
    for _, f in _cerca(docs, r"metodo\s*[\"“”']?\s*[ABC]\b", n=10):
        m = re.search(r"metodo\s*[\"“”']?\s*([ABC])\b", f)
        if m and re.search(r"anomal|allegato\s+II\.2", f, re.I):
            return {"si": True, "metodo": m.group(1), "frase": f}
    return None


def subappalto(docs):
    for _, f in _cerca(docs, r"subappalt", n=40):
        if re.search(r"subappalto\s+non\s+(?:è|e')?\s*(?:ammesso|consentito)|non\s+(?:è|e')\s*ammesso\s+il\s+subappalto", f, re.I) and not re.search(r"a cascata|ulteriore subappalto|mancat|mancanza|non indic", f, re.I):
            return {"ammesso": False, "frase": f}
    return None


def avvalimento(docs):
    for _, f in _cerca(docs, r"avvaliment", n=30):
        if re.search(r"non\s+(?:è|e')?\s*(?:ammesso|consentito)|vietat|escluso", f, re.I) and not re.search(r"premial|soggettiv|ordine generale|camera di commercio|miglior|ausiliari|medesima gara|stessa gara", f, re.I):
            return {"ammesso": False, "frase": f}
    return None


def garanzia(docs):
    for _, f in _cerca(docs, r"garanzia provvisoria", n=20):
        if re.search(r"non\s+(?:è|e')?\s*richiest|non\s+è\s+dovut|non\s+si\s+richiede", f, re.I):
            return {"perc": 0, "frase": f}
        m = re.search(r"(\d(?:[,.]\d{1,2})?)\s*(?:%|per\s*cento)", f, re.I)
        if m and 0.5 <= float(m.group(1).replace(",", ".")) <= 2:
            return {"perc": float(m.group(1).replace(",", ".")), "frase": f}
    return None


def estrai(testi, valore=None, anac=None):
    docs = _testo(testi or [])
    if not docs:
        return {}
    return {k: v for k, v in {
        "categorie": categorie(docs, valore, anac), "sopralluogo": sopralluogo(docs), "chiarimenti": chiarimenti(docs),
"durata": durata(docs), "penale": penale(docs), "anticipazione": anticipazione(docs),
        "esclusione": esclusione_automatica(docs), "subappalto": subappalto(docs), "avvalimento": avvalimento(docs),
        "garanzia": garanzia(docs)}.items() if v}
