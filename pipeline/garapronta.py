#!/usr/bin/env python3
"""GaraPronta — pipeline giornaliera.

1. Scarica TUTTI gli avvisi pubblicati ieri sulla Piattaforma di pubblicità legale ANAC.
2. Salva un estratto compatto in data/AAAA/MM/GG.json.gz (lo storico è nostro).
3. Legge gli iscritti dalla lista Brevo "Prova Gratuita".
4. Per ogni iscritto sceglie: bandi di lavori, indagini di mercato ("cerchiamo imprese da invitare"),
   elenchi di imprese aperti, e il riepilogo degli affidamenti diretti nella sua regione.
5. Invia l'email tramite Brevo. In modalità prova (default) scrive SOLO agli indirizzi con "+test".

Variabili d'ambiente: BREVO_API_KEY (secret), BREVO_LIST_ID (default 5),
DATA (gg/mm/aaaa, default ieri), LIVE=1 per inviare a tutti, DRY=1 per non inviare nulla.
"""
import re
import gzip, html, json, os, sys, time, urllib.parse, urllib.request, urllib.error
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

ANAC = "https://pubblicitalegale.anticorruzione.it/api/v0/avvisi"
BREVO = "https://api.brevo.com/v3"
SITE = "https://garapronta.github.io/garapronta/"
SENDER = {"name": "GaraPronta", "email": "garapronta@gmail.com"}

NUTS_REGIONE = {
    "ITC1": "Piemonte", "ITC2": "Valle d'Aosta", "ITC3": "Liguria", "ITC4": "Lombardia",
    "ITH1": "Trentino-Alto Adige", "ITH2": "Trentino-Alto Adige", "ITH3": "Veneto",
    "ITH4": "Friuli-Venezia Giulia", "ITH5": "Emilia-Romagna", "ITI1": "Toscana", "ITI2": "Umbria",
    "ITI3": "Marche", "ITI4": "Lazio", "ITF1": "Abruzzo", "ITF2": "Molise", "ITF3": "Campania",
    "ITF4": "Puglia", "ITF5": "Basilicata", "ITF6": "Calabria", "ITG1": "Sicilia", "ITG2": "Sardegna",
}
# Ribassi mediani vincenti misurati su 3.730 esiti di lavori (60 giorni a nov. 2026).
RIBASSO = {"OG 1": 13.0, "OG 3": 14.6, "OG 8": 19.2}
RIBASSO_TUTTI = 14.7


# ---------------------------------------------------------------- utilità
def http_json(url, data=None, headers=None, method=None, tries=4):
    h = {"accept": "application/json", "user-agent": "Mozilla/5.0 GaraPronta"}
    h.update(headers or {})
    body = json.dumps(data).encode() if data is not None else None
    if body is not None:
        h["content-type"] = "application/json"
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=body, headers=h, method=method)
            with urllib.request.urlopen(req, timeout=60) as r:
                txt = r.read().decode()
                return json.loads(txt) if txt else {}
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == tries - 1:
                raise RuntimeError(f"HTTP {e.code} su {url.split('?')[0]}: {e.read()[:300]!r}")
        except Exception:
            if i == tries - 1:
                raise
        time.sleep(2 * (i + 1))


def sezione(tmpl, lettera):
    for s in tmpl.get("sections") or []:
        if (s.get("name") or "").startswith(f"SEZ. {lettera}"):
            return s
    return {}


def trova(obj, chiave):
    """Primo valore di `chiave` ovunque dentro obj."""
    if isinstance(obj, dict):
        if chiave in obj and obj[chiave] not in (None, "", []):
            return obj[chiave]
        for v in obj.values():
            r = trova(v, chiave)
            if r not in (None, "", []):
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = trova(v, chiave)
            if r not in (None, "", []):
                return r
    return None


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def euro(v):
    if v is None:
        return "importo n.d."
    return f"{v:,.0f} €".replace(",", ".")


def euro2(v):
    """Prezzo unitario con i centesimi: 150,54 €."""
    if v is None:
        return ""
    return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def pulisci(t):
    return html.unescape(" ".join((t or "").split()))


def ente_bello(t):
    t = pulisci(t)
    if t.isupper():
        piccole = {"di", "del", "della", "dei", "delle", "e", "per", "la", "il", "lo", "d'"}
        t = " ".join(w.lower() if w.lower() in piccole else w.capitalize() for w in t.split())
        t = t[:1].upper() + t[1:]
    return t


# ---------------------------------------------------------------- 1. ANAC
def scarica(giorno):
    out, page = [], 0
    while True:
        u = f"{ANAC}?dataPubblicazioneStart={giorno}&dataPubblicazioneEnd={giorno}&page={page}&size=100"
        j = http_json(u)
        out += j.get("content") or []
        if j.get("last") or not j.get("content"):
            break
        page += 1
        time.sleep(0.2)
    return out



def _campi(x, path=""):
    """Tutte le coppie (percorso, valore) di un pezzo di template ANAC."""
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _campi(v, f"{path}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _campi(v, f"{path}[{i}]")
    else:
        yield path, x

def estrai(a):
    t = ((a.get("templates") or [{}])[0] or {}).get("template") or {}
    A, B, C = sezione(t, "A"), sezione(t, "B"), sezione(t, "C")
    items = []
    for it in C.get("items") or []:
        nuts = it.get("luogo_nuts") or trova(it, "luogo_nuts") or ""
        if isinstance(nuts, list):
            nuts = nuts[0] if nuts else ""
        aggi = []
        for g in (it.get("aggiudicatari") or []) + (it.get("aggiudicatari_ad") or []):
            for s in g.get("soggetti") or []:
                aggi.append({"nome": s.get("denominazione"), "cf": s.get("codice_fiscale")})
        items.append({
            "cig": it.get("cig"),
            "cup": [c for c in re.findall(r"\b[A-Z]\d{2}[A-Z0-9]{12}\b", json.dumps(it.get("cup") or trova(it, "cup") or ""))],
            "natura": it.get("natura_principale"),
            "descr": pulisci(it.get("descrizione"))[:1200],
            "cpv": trova(it.get("cpv"), "codice") if isinstance(it.get("cpv"), (list, dict)) else it.get("cpv"),
            "valore": num(it.get("valore_complessivo_stimato")) or num(it.get("valore_affidamento")),
            "vincente": num(it.get("valore_offerta_vincente")),
            "nuts": nuts if isinstance(nuts, str) else str(nuts),
            "istat": it.get("luogo_istat"),
            "cat": [c.get("codice") for c in (it.get("categorie") or []) if isinstance(c, dict) and c.get("codice")],
            "scadenza": it.get("termine_ricezione"),
            "criterio": trova(it.get("criteri_aggiudicazione"), "criterio") or None,
            "aggiudicatari": aggi,
        })
    return {
        "id": a.get("idAvviso"), "appalto": a.get("idAppalto"),
        "tipologia": a.get("tipologia"), "scheda": a.get("codiceScheda"), "tipo": a.get("tipo"),
        "pubblicato": a.get("dataPubblicazione"), "scadenza": a.get("dataScadenza"),
        "titolo": pulisci((t.get("metadata") or {}).get("titolo"))[:1200],
        "ente": ente_bello(trova(A, "denominazione_amministrazione") or ""),
        "procedura": trova(B, "tipo_procedura_aggiudicazione"),
        "link": trova(B, "documenti_di_gara_link") or trova(C, "documenti_di_gara_link"),
        "ted": (t.get("metadata") or {}).get("link_eform_ted"),
        "cf_ente": next((str(v) for k, v in _campi(A) if "codice_fiscale" in k and re.fullmatch(r"\d{11}", str(v or ""))), ""),
        "items": items,
    }


def salva(giorno, avvisi):
    d = datetime.strptime(giorno, "%d/%m/%Y")
    path = f"data/{d:%Y/%m/%d}.json.gz"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(avvisi, f, ensure_ascii=False, separators=(",", ":"))
    return path


# ---------------------------------------------------------------- 2. iscritti
CLASSI = {"I": 258_000, "II": 516_000, "III": 1_033_000, "III-BIS": 1_500_000, "IV": 2_582_000, "IV-BIS": 3_500_000,
          "V": 5_165_000, "VI": 10_329_000, "VII": 15_494_000, "VIII": 10**12}
CONFINANTI = {
    "Piemonte": ["Valle d'Aosta", "Lombardia", "Liguria", "Emilia-Romagna"], "Valle d'Aosta": ["Piemonte"],
    "Lombardia": ["Piemonte", "Emilia-Romagna", "Veneto", "Trentino-Alto Adige"], "Trentino-Alto Adige": ["Lombardia", "Veneto"],
    "Veneto": ["Lombardia", "Trentino-Alto Adige", "Friuli-Venezia Giulia", "Emilia-Romagna"], "Friuli-Venezia Giulia": ["Veneto"],
    "Liguria": ["Piemonte", "Emilia-Romagna", "Toscana"], "Emilia-Romagna": ["Lombardia", "Veneto", "Toscana", "Marche", "Liguria", "Piemonte"],
    "Toscana": ["Liguria", "Emilia-Romagna", "Umbria", "Marche", "Lazio"], "Umbria": ["Toscana", "Marche", "Lazio"],
    "Marche": ["Emilia-Romagna", "Toscana", "Umbria", "Lazio", "Abruzzo"], "Lazio": ["Toscana", "Umbria", "Marche", "Abruzzo", "Molise", "Campania"],
    "Abruzzo": ["Marche", "Lazio", "Molise"], "Molise": ["Abruzzo", "Lazio", "Campania", "Puglia"],
    "Campania": ["Lazio", "Molise", "Puglia", "Basilicata"], "Puglia": ["Molise", "Campania", "Basilicata"],
    "Basilicata": ["Campania", "Puglia", "Calabria"], "Calabria": ["Basilicata", "Sicilia"], "Sicilia": ["Calabria"], "Sardegna": [],
}


def regioni_di(u):
    """Una o più regioni dal profilo: 'Abruzzo, Lazio' -> ['Abruzzo', 'Lazio']."""
    return [x.strip() for x in re.split(r"[,;/]+", u.get("regione") or "") if x.strip() and x.strip().lower() != "tutta italia"]


def leggi_soa(testo):
    """'OG8-III, OS21, OS 12-B' -> (['OG 8', 'OS 21', 'OS 12-B'], {'OG 8': 'III'})"""
    cats, classi = [], {}
    for pezzo in re.split(r"[,;/]+", testo or ""):
        t = pezzo.strip().upper().replace(" ", "")
        m = re.match(r"^(OG|OS)(\d{1,2})(-?[AB])?(?:[-\s]*(VIII|VII|VI|V|IV-?BIS|IV|III-?BIS|III|II|I))?$", t)
        if not m:
            if t == "ALTRA":
                cats.append("ALTRA")
            continue
        c = f"{m.group(1)} {int(m.group(2))}" + (("-" + m.group(3).strip("-")) if m.group(3) else "")
        cats.append(c)
        if m.group(4):
            classi[c] = m.group(4).replace("BIS", "-BIS").replace("--", "-")
    return cats, classi


def iscritti(key, lista):
    out, off = [], 0
    while True:
        j = http_json(f"{BREVO}/contacts/lists/{lista}/contacts?limit=500&offset={off}", headers={"api-key": key})
        cs = j.get("contacts") or []
        for c in cs:
            at = c.get("attributes") or {}
            soa, classi = leggi_soa(at.get("SOA") or "")
            import tecnici as _T
            out.append({**(_T.leggi_profilo(at.get("SOA")) if (at.get("SETTORE") or "").strip() == "Servizi tecnici" else {}),
                        "email": c["email"], "soa": soa, "classi": classi, "regione": (at.get("REGIONE") or "Tutta Italia").strip(),
                        "settore": (at.get("SETTORE") or "Lavori edili").strip(),
                        "specialita": [x.strip() for x in (at.get("SPECIALITA") or "").split(";") if x.strip()],
                        "enti": [x for x in (at.get("ENTI") or "").split(",") if x.strip()],
                        "no_enti": [x for x in (at.get("ENTI_NO") or "").split(",") if x.strip()]})
        if len(cs) < 500:
            break
        off += 500
    return out


# ---------------------------------------------------------------- 3. scelta gare
_COMUNI = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "comuni_regioni.json")))


def _norm(t):
    import unicodedata, re
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9]+", " ", t).strip()


def regione(it):
    n = str(it.get("nuts") or "")
    if n[:4] in NUTS_REGIONE:
        return NUTS_REGIONE[n[:4]]
    for campo in (it.get("istat"), n):
        if campo and _norm(campo) in _COMUNI:
            return _COMUNI[_norm(campo)]
    return None


def per_iscritto(avvisi, u):
    tutta = u["regione"].lower() in ("tutta italia", "")
    soa = set(u["soa"])
    altro = "ALTRA" in soa or not soa
    regs = set(regioni_di(u))
    # SOLO le regioni scelte dall'abbonato (Pierfranco, 3/12/2026: "solo Lazio e Abruzzo").
    # Le regioni confinanti entrano solo se l'abbonato lo chiede esplicitamente nel profilo ("vicine": true).
    vicine = ({v for r in regs for v in CONFINANTI.get(r, [])} - regs) if u.get("vicine") else set()

    def zona(it):
        if tutta:
            return "dentro"
        r = regione(it)
        return "dentro" if r in regs else ("vicina" if r in vicine else None)

    def cat_ok(it):
        return altro or not it["cat"] or soa & set(it["cat"])

    bandi, indagini, elenchi, diretti, esiti, cercano = [], [], [], [], [], []
    for a in avvisi:
        if a["tipo"] != "avviso":
            continue
        for it in a["items"]:
            if (it.get("natura") or "").lower() != "lavori" and a["tipologia"] != "ELENCHI_OPERATORI_ECONOMICI":
                continue
            z = zona(it)
            riga = (a, it)
            # "cercano te": la tua categoria è tra le secondarie di una gara la cui prevalente non hai (anche fuori zona)
            if (a["tipologia"] in ("BANDI", "INDAGINI_DI_MERCATO_SOTTO_SOGLIA") and not altro and it.get("cat")
                    and prevalente(it) not in soa and soa & set(it["cat"]) and z in ("dentro", "vicina")):
                cercano.append(riga)
                continue
            if not z:
                continue
            it["_zona"] = z
            if a["tipologia"] == "BANDI" and cat_ok(it):
                bandi.append(riga)
            elif a["tipologia"] == "INDAGINI_DI_MERCATO_SOTTO_SOGLIA" and cat_ok(it):
                indagini.append(riga)
            elif a["tipologia"] == "ELENCHI_OPERATORI_ECONOMICI" and z == "dentro":
                elenchi.append(riga)
            elif a["tipologia"] == "AFFIDAMENTI_DIRETTI_SOTTO_SOGLIA" and z == "dentro":
                diretti.append(riga)
            elif a["tipologia"] == "RISULTATI" and it.get("aggiudicatari") and cat_ok(it) and z == "dentro":
                esiti.append(riga)
    oggi = datetime.now(timezone.utc).date()

    def aperta(r):
        a, it = r
        s = scad_di(it, a)
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).date() >= oggi
        except Exception:
            return True
    key = lambda r: (0 if r[1].get("_zona") == "dentro" else 1, -(r[1].get("valore") or 0))
    bandi = [r for r in bandi if aperta(r)]
    indagini = [r for r in indagini if aperta(r)]
    # le regioni vicine entrano solo se nella tua regione oggi c'è poco (sotto le 5 occasioni)
    if len([r for r in bandi + indagini if r[1].get("_zona") == "dentro"]) >= 5:
        bandi = [r for r in bandi if r[1].get("_zona") == "dentro"]
        indagini = [r for r in indagini if r[1].get("_zona") == "dentro"]
    PER_ISCRITTO_EXTRA["esiti"] = sorted(esiti, key=key)
    PER_ISCRITTO_EXTRA["cercano"] = sorted([r for r in cercano if aperta(r)], key=key)[:6]
    PER_ISCRITTO_EXTRA["classi"] = u.get("classi") or {}
    PER_ISCRITTO_EXTRA["mov"] = movimenti_enti(avvisi, u)
    PER_ISCRITTO_EXTRA["seguiti"] = set(seguiti(u))
    # affidamenti diretti: prima quelli delle sue categorie, poi i più grandi
    PER_ISCRITTO_EXTRA["diretti_top"] = sorted(
        [r for r in diretti if r[1].get("aggiudicatari")],
        key=lambda r: (0 if (r[1]["cat"] and not altro and soa & set(r[1]["cat"])) else 1, -(r[1].get("valore") or 0)))
    return sorted(bandi, key=key), sorted(indagini, key=key), elenchi[:5], diretti


PER_ISCRITTO_EXTRA = {}

# Imprese che hanno chiesto di non comparire (codice fiscale/P.IVA o nome, uno per riga)
try:
    RIMOZIONI = {l.strip().upper() for l in open(os.path.join(os.path.dirname(__file__), "rimozioni.txt"), encoding="utf-8")
                 if l.strip() and not l.startswith("#")}
except FileNotFoundError:
    RIMOZIONI = set()


def imprese(it):
    """Nomi degli aggiudicatari, tranne chi ha chiesto la rimozione."""
    out = []
    for g in it.get("aggiudicatari") or []:
        nome, cf = (g.get("nome") or "").strip(), (g.get("cf") or "").strip().upper()
        if not nome:
            continue
        out.append("Impresa (dato rimosso su richiesta)" if cf in RIMOZIONI or nome.upper() in RIMOZIONI else nome)
    return out


def ribasso(it):
    v, w = it.get("valore"), it.get("vincente")
    if v and w and 0 < w < v:
        r = (v - w) / v * 100
        return round(r, 1) if r < 60 else None
    return None


RESOCONTI = {}

# ---------------------------------------------------------------- 4. email
# Stile del sito: sfondo #f5f5f7, accento blu iPhone #007aff, schede bianche arrotondate.
BLU, INK, INK2, INK3 = "#007aff", "#1d1d1f", "#6e6e73", "#86868b"
# logo (28/12/2026): G ad anello con il punto blu. Nelle pagine è un disegno dentro la pagina, nelle email un'immagine (le email non mostrano i disegni SVG)
LOGO = '<svg viewBox="8 8 48 48" width="18" height="18" aria-hidden="true" style="vertical-align:-3px;margin-right:7px"><path d="M46.14 17.86A20 20 0 1 0 52 32" fill="none" stroke="currentColor" stroke-width="8"/><circle cx="32" cy="32" r="8" fill="#007aff"/></svg>'
ICONE = '<link rel="icon" href="https://garapronta.github.io/garapronta/logo/favicon.svg" type="image/svg+xml"><link rel="icon" href="https://garapronta.github.io/garapronta/logo/favicon-32.png" sizes="32x32"><link rel="apple-touch-icon" href="https://garapronta.github.io/garapronta/logo/apple-touch-icon.png">'
LOGO_EMAIL = '<img src="https://garapronta.github.io/garapronta/logo/simbolo-88.png" width="22" height="22" alt="" style="vertical-align:-5px;margin-right:8px;border:0">'
FONT = "-apple-system,BlinkMacSystemFont,'SF Pro Display','Segoe UI',Helvetica,Arial,sans-serif"


def pill(testo, fg, bg):
    return (f'<span style="display:inline-block;background:{bg};color:{fg};border-radius:999px;'
            f'padding:5px 11px;font-size:12px;font-weight:600;line-height:1">{testo}</span>')


def giorni_a(s):
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo:            # le date ANAC sono in UTC: al cliente si mostra SEMPRE l'ora italiana
            from zoneinfo import ZoneInfo
            d = d.astimezone(ZoneInfo("Europe/Rome"))
            return d, (d.date() - datetime.now(ZoneInfo("Europe/Rome")).date()).days
        # data senza fuso (es. scadenza letta dalla pagina del portale): è già ora italiana
        return d, (d.date() - datetime.now().date()).days
    except Exception:
        return None, None


CAMPI_VERIFICA = None      # {cig: ["scadenza", "ora", "durata", ...]}: dati che il controllo finale non ha potuto confermare
VERIFICA_TXT = "in verifica: i documenti riportano dati diversi, controlla sul portale dell'ente"


def campi_in_verifica(cig):
    """Campi segnati da tools/controllo_finale.py: nella scheda e nell'email si scrive 'in verifica' al posto del dato dubbio."""
    global CAMPI_VERIFICA
    if CAMPI_VERIFICA is None:
        try:
            CAMPI_VERIFICA = {c: g.get("in_verifica") or [] for c, g in json.load(open("abbonati/controllo_finale.json"))["gare"].items()}
        except Exception:
            CAMPI_VERIFICA = {}
    return CAMPI_VERIFICA.get(cig) or []


def scad_pill(s, cig=None):
    if cig and "scadenza" in campi_in_verifica(cig):
        return pill("Scadenza in verifica", "#b45309", "#fff4e0")
    d, gg = giorni_a(s) if s else (None, None)
    if d is None:
        return ""
    if gg <= 7:
        return pill(f"⏱ {gg} giorni · {d:%d/%m}", "#c2410c", "#fdeee6")
    return pill(f"Scade il {d:%d/%m} · {gg} gg", INK, "#f0f0f3")


def frase(t):
    t = t or ""
    if sum(ch.isupper() for ch in t) > 0.6 * max(1, sum(ch.isalpha() for ch in t)):
        t = t.lower().capitalize()
    return t


_PREFISSI = re.compile(
    r"^\s*(?:(?:procedura|gara)\s+(?:aperta|negoziata|ristretta|telematica)[^:]*?(?:per|relativa a|avente ad oggetto)\s+)?"
    r"(?:l['’]\s*)?(?:affidamento|appalto|esecuzione|realizzazione)?\s*(?:dei|degli|del|delle|di)?\s*"
    r"(?:lavori|opere|intervent[io])\s+(?:di|per|relativ[io] a)\s+", re.I)
_CODICI = re.compile(r"\s*[-–,;(]?\s*\b(?:CIG|CUP)\b\s*[:n.°]*\s*[A-Z0-9]{10,15}\)?", re.I)


def pulito(t):
    """Oggetto della gara leggibile e completo: niente maiuscolo urlato, niente formule burocratiche, niente CIG/CUP."""
    t = (t or "").replace('\\"', '"').replace("\\", "").replace("_", " ")
    t = re.sub(r"\[(dup|copia|test)\]\s*", "", t, flags=re.I)
    t = re.sub(r"\s*[\"“]?\s*importo (complessivo|totale|dell'intervento|lavori)[^\n]*$", "", t, flags=re.I)
    t = re.sub(r"\s+", " ", _CODICI.sub("", t)).strip(" .-–:;\"'“”_")
    t = frase(t)
    r = _PREFISSI.sub("", t, count=1).strip(" .-–:;\"'“”_")
    if len(r) > 12:
        t = r[0].upper() + r[1:]
    # nomi propri dopo via/viale/piazza…: "viale giulio cesare" -> "viale Giulio Cesare"
    stop = r"(?:e|ed|di|del|della|dello|dei|degli|delle|nel|nella|in|a|al|alla|per|con|tra|da|anno|lotto|importo|cig|cup)\b"
    nome = r"(?!" + stop + r")[a-zà-ù'’]+"
    return re.sub(r"\b(via|viale|piazza|piazzale|corso|largo|vicolo|località|loc\.|frazione di|frazione|comune di)\s+(" + nome + r"(?: (?:" + nome + r"|della|delle|del|di)){0,3})",
                  lambda m: m.group(1) + " " + " ".join(w if re.fullmatch(stop, w) else w[:1].upper() + w[1:] for w in m.group(2).split(" ")),
                  t, flags=re.I)


# ---------------------------------------------------------------- motore "quanto offrire" (banca dati ANAC)
_IND = {}


def _indici():
    if "r" not in _IND:
        try:
            _IND["r"] = json.load(gzip.open("indici/ribassi.json.gz", "rt"))
            _IND["e"] = json.load(gzip.open("indici/enti.json.gz", "rt"))
        except Exception:
            _IND["r"], _IND["e"] = {}, {}
    return _IND["r"], _IND["e"]


def anni_txt():
    a = (_indici()[0] or {}).get("anni") or [2023, 2025]
    return f"{min(a)}-{max(a)}"


def _nome(s):
    s = (s or "").upper().replace("'", " ")
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", s)).strip()


SOCIETA = re.compile(r"\b(S\.?\s?R\.?\s?L|S\.?\s?P\.?\s?A|S\.?\s?N\.?\s?C|S\.?\s?A\.?\s?S|SOC\.?|SOCIETA|COOP|CONSORZIO|CONSORTILE|S\.?C\.?A\.?R\.?L|SCARL|S\.?C\.?R\.?L|GROUP|SPA|SRL|SRLS|S\.?R\.?L\.?S|ONLUS|FONDAZIONE|ASSOCIAZIONE|RTI|ATI)\b", re.I)


def pubblico(nome):
    """Nomi delle imprese nelle pagine web: tutti, tranne chi ha chiesto la rimozione."""
    parti = [x.strip() for x in (nome or "").split("+")]
    return " + ".join("Impresa (dato rimosso su richiesta)" if x.upper() in RIMOZIONI else x for x in parti if x)


FASCE = [(150_000, "f1", "sotto i 150.000 €"), (1_000_000, "f2", "tra 150.000 € e 1 milione"),
         (5_382_000, "f3", "tra 1 e 5,4 milioni"), (10**12, "f4", "sopra la soglia europea")]


def fascia(v):
    for lim, k, txt in FASCE:
        if (v or 0) < lim:
            return k, txt
    return "f4", FASCE[-1][2]


def criterio(it):
    """Prezzo più basso o offerta economicamente più vantaggiosa: dall'avviso o, se c'è, dal resoconto dei documenti."""
    testi = [it.get("criterio") or ""]
    res = RESOCONTI.get(it.get("cig") or "") or {}
    testi += [p.get("v", "") for p in res.get("punti") or [] if (p.get("t") or "").lower().startswith("criterio")]
    t = " ".join(testi).lower()
    if re.search(r"prezzo pi[uù] basso|minor prezzo|massimo ribasso", t):
        return "prezzo"
    if re.search(r"vantaggios|oepv|qualit[aà]/prezzo|punteggio tecnico", t):
        return "oepv"
    return criterio_documenti(it.get("cig"))


_CRIT = {}


# Criterio letto dai documenti: le frasi che lo dichiarano ("criterio del minor prezzo", "miglior rapporto qualità/prezzo")
# pesano 3, gli indizi (art. 108 c.3, esclusione automatica, commissione giudicatrice, punteggio tecnico...) 1-2.
# Verificato il 20/12/2026 su 112 gare lette per intero: 109 giuste, 1 diversa (dove ha ragione questa lettura), 2 senza criterio
# (la regola precedente: 98 giuste, 4 sbagliate, 10 senza criterio). Studio in tools/test_criterio/.
# (peso, regola): le frasi che dichiarano il criterio pesano 3, gli indizi 1
_P_CRIT = [(3, r"criterio (?:del|di) (?:minor|miglior) prezzo|criterio del prezzo pi[uù] basso"),
         (3, r"criteri[oa] (?:di aggiudicazione|del)\s*[:.]?\s*(?:prescelto\s*)?\(?(?:il |del |quello del )?(?:minor prezzo|miglior prezzo|prezzo pi[uù] basso|massimo ribasso)"),
         (3, r"(?:aggiudica\w*|affidat\w*)[^.]{0,60}(?:al|con il|secondo il|mediante il) (?:criterio del )?(?:minor prezzo|prezzo pi[uù] basso)"),
         (1, r"art(?:icolo|\.)?\s*108,?\s*(?:comma|c\.)\s*3\b"),
         (2, r"(?<!non )(?<!non si applica l')(?<!non si procede all')esclusione automatica delle offerte (?:anomale|che presentano)"),
         (1, r"massimo ribasso (?:percentuale|unico|sull)"),
         (2, r"(?:nessuna|senza|non (?:è )?(?:richiesta|prevista) (?:alcuna |l')?)offerta tecnica")]
_O_CRIT = [(3, r"miglior rapporto qualit[aà] ?/ ?prezzo"),
         (3, r"criterio dell'offerta economicamente pi[uù] vantaggiosa"),
         (3, r"criteri[oa] di aggiudicazione\s*[:.]?\s*(?:prescelto\s*)?\(?(?:l'|dell'|quello dell')?offerta economicamente pi[uù] vantaggiosa(?! .{0,40}minor prezzo)"),
         (1, r"offerta economicamente pi[uù] vantaggiosa(?! .{0,40}minor prezzo)"),
         (1, r"art(?:icolo|\.)?\s*108,?\s*(?:comma|c\.)\s*[12]\b"),
         (2, r"busta (?:tecnica|b[ -]+offerta tecnica)"), (2, r"commissione giudicatrice"),
         (2, r"punteggio (?:tecnico|relativo all'offerta tecnica|dell'offerta tecnica)"),
         (2, r"criteri (?:e sub-?criteri )?di valutazione dell'offerta tecnica"),
         (2, r"\b(?:70|80|75|85|90) ?punti\b[^.]{0,80}offerta tecnica|offerta tecnica[^.]{0,80}\b(?:70|80|75|85|90) ?punti\b")]

def _punteggi_criterio(t):
    t = t.replace("’", "'").replace("`", "'").replace("della offerta", "dell'offerta").replace("dell' offerta", "dell'offerta")
    p = sum(w * len(re.findall(x, t)) for w, x in _P_CRIT)
    o = sum(w * len(re.findall(x, t)) for w, x in _O_CRIT)
    return p, o

def _decidi_criterio(t, forte=False):
    p, o = _punteggi_criterio(t)
    k = 3 if forte else 2
    m = 4 if forte else 2
    if p >= m and p >= k * o: return "prezzo", p, o
    if o >= m and o >= k * p: return "oepv", p, o
    return None, p, o


def criterio_documenti(cig):
    """Criterio letto dai documenti che regolano la gara (bando, disciplinare, lettera d'invito, avviso), letti per intero;
    se non lo dichiarano, dagli altri documenti con una soglia più alta."""
    import glob
    if not cig:
        return None
    if cig not in _CRIT:
        out = None
        for f in sorted(glob.glob(f"testi/*/*/*/{cig}/testi.json.gz"), reverse=True)[:1]:
            try:
                d = json.load(gzip.open(f, "rt"))
            except Exception:
                d = []
            reg = [x for x in d if x.get("tipo") in ("bando", "disciplinare", "lettera_invito", "avviso")]
            altri = [x for x in d if x.get("tipo") not in ("bando", "disciplinare", "lettera_invito", "avviso", "computo", "elenco_prezzi", "relazione", "dgue")]
            for gruppo, forte in ((reg, False), (altri, True)):
                if gruppo and not out:
                    t = re.sub(r"\s+", " ", " ".join(x.get("testo") or "" for x in gruppo).lower())
                    out = _decidi_criterio(t, forte)[0]
        _CRIT[cig] = out
    return _CRIT[cig]


def _reg_anac(it):
    R, _ = _indici()
    k = _nome(regione(it) or "").replace(" ", "")
    return [x for x in (R.get("regione") or {}) if _nome(x).replace(" ", "") == k or ("TRENTINO" in k and ("TRENTO" in x or "BOLZANO" in x))]


def ente_anac(nome):
    """L'ente nell'anagrafe ANAC, anche quando lo chiama in un altro modo ("Provincia di Latina" = "Amministrazione Provinciale di Latina")."""
    _, E = _indici()
    n = _nome(nome)
    prove = [n]
    m = re.match(r"(?:AMMINISTRAZIONE PROVINCIALE|PROVINCIA)(?: DI| DE| DELL| DELLA)? (.+)$", n)
    if m:
        x = m.group(1)
        prove += [f"AMMINISTRAZIONE PROVINCIALE DI {x}", f"AMMINISTRAZIONE PROVINCIALE {x}", f"PROVINCIA DI {x}", f"AMMINISTRAZIONE PROVINCIALE DE {x}"]
    m = re.match(r"COMUNE (?:DI )?(.+)$", n)
    if m:
        prove += [f"COMUNE DI {m.group(1)}", f"COMUNE {m.group(1)}"]
    for p in prove:
        if E.get(p):
            return E[p]
    return {}


def procedura_tipo(a, it):
    """Aperta o negoziata: decide quali gare sono confrontabili (i ribassi delle due sono molto diversi)."""
    t = " ".join(str(x or "") for x in (a.get("procedura"), a.get("tipologia"), a.get("titolo"), it.get("descr"))).lower()
    if "indagin" in t or "negoziata" in t or "manifestazione di interesse" in t:
        return "negoziata"
    if "ristretta" in t:
        return "ristretta"
    return "aperta"


def storico(a, it):
    """Ribasso nelle gare simili: GARE GEMELLE (pipeline/ribassi.py), con il vecchio calcolo per fasce come riserva."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import ribassi as _RB
        R, E = _indici()
        ente = ente_anac(a.get("ente"))
        cf = a.get("cf_ente") or ente.get("cf") or ""
        prov = ente.get("prov") or ""
        regs = _reg_anac(it)
        pv = (prevalente(it) or "").replace(" ", "")
        cr = criterio(it)
        pr = procedura_tipo(a, it)
        stm = _RB.stima(cf, prov, regs[0] if regs else (regione(it) or "").upper(), pv, it.get("valore"), cr, pr,
                        " ".join(str(x or "") for x in (a.get("titolo"), it.get("descr"))), it.get("cpv") or "",
                        comune=it.get("istat") or "")
        if stm and pv:
            crtxt = {"prezzo": "al prezzo più basso", "oepv": "con offerta economicamente più vantaggiosa"}.get(cr, "")
            prtxt = {"aperta": "procedure aperte", "negoziata": "procedure negoziate", "ristretta": "procedure ristrette"}.get(pr, "gare")
            descr = f"{stm['n']} {prtxt} {crtxt} più vicine e più simili a questa ({stm['zona']}, stesso tipo di lavoro e importo vicino)".replace("  ", " ")
            sg = soglia_anomalia(it.get("cig"))
            ea = (sg or {}).get("esclusione_automatica")
            curva = None
            try:
                if MOSTRA_CURVA and cr == "prezzo" and stm.get("_distrib"):
                    curva = {"d": [[r, round(w, 6), n] for r, w, n in stm["_distrib"]], "ea": ea,
                             "si": _RB.riassunto_curva(stm["_distrib"], True) if ea != "no" else None,
                             "no": _RB.riassunto_curva(stm["_distrib"], False) if ea != "si" else None}
            except Exception as ex:
                print("  curva di vittoria non calcolata:", ex)
                curva = None
            stm.pop("_distrib", None)
            return {"med": stm["med"], "p25": stm["p25"], "p75": stm["p75"], "n": stm["n"], "off": stm["offerte_tipiche"],
                    "lo80": stm.get("lo80"), "hi80": stm.get("hi80"), "soglia": sg, "curva": curva,
                    "descr": descr, "cat": pv, "livello": "gemelle", "dove": stm["zona"], "ultime": stm["simili"], "gemelle": stm}
    except Exception as ex:
        print("  gare gemelle non calcolate:", ex)
    return storico_fasce(a, it)


def storico_fasce(a, it):
    """Ribassi vincenti in gare SIMILI: stessa categoria prevalente, stessa fascia d'importo e stesso criterio.
    Si parte dalla zona più stretta (stesso ente) e si allarga a provincia, regione, Italia solo se i casi sono pochi."""
    R, E = _indici()
    if not R:
        return None
    pv = prevalente(it)
    if not pv:
        return None
    c = pv.replace(" ", "")
    S = R.get("simili") or {}
    ente = E.get(_nome(a.get("ente")))
    cf, prov = (ente or {}).get("cf"), (ente or {}).get("prov")
    regs = _reg_anac(it)
    f, ftxt = fascia(it.get("valore"))
    cr = criterio(it)
    crtxt = {"prezzo": "al prezzo più basso", "oepv": "con offerta economicamente più vantaggiosa"}.get(cr, "")
    tentativi = []
    for sig, k, zona in [("E", cf, a.get("ente")), ("P", prov, f"in provincia di {titolo_ente(prov or '')}"),
                         *[("R", r, f"in {regione(it)}") for r in regs[:1]], ("I", "IT", "in Italia")]:
        if not k:
            continue
        if cr:
            tentativi.append((f"{sig}|{k}|{c}|{f}|{cr}", sig, zona, True, True))
        tentativi.append((f"{sig}|{k}|{c}|{f}", sig, zona, True, False))
    # stesso ente anche senza fascia, prima di allargare alla regione
    if cf:
        tentativi.insert(2 if cr else 1, (f"E|{cf}|{c}", "E", a.get("ente"), False, False))
    for chiave, sig, zona, con_f, con_c in tentativi:
        x = S.get(chiave)
        if x and x["n"] >= 6:
            liv = {"E": "ente", "P": "provincia", "R": "regione", "I": "italia"}[sig]
            descr = f"{x['n']} gare {c}" + (f" {ftxt}" if con_f else "") + (f" {crtxt}" if con_c else "") + f" {'di ' + zona if sig == 'E' else zona}"
            ult = x.get("ultime") or (S.get(f"E|{cf}|{c}") or {}).get("ultime") or []
            return {**x, "ultime": ult, "livello": liv, "dove": zona, "cat": c, "descr": descr.strip()}
    # vecchio indice come ultima risorsa
    s0 = (R.get("ente", {}).get(cf, {}).get(c) if cf else None)
    if s0 and s0["n"] >= 3:
        return {**s0, "livello": "ente", "dove": a.get("ente"), "cat": c, "descr": f"{s0['n']} gare {c} di {a.get('ente')}"}
    return None


# ---------------------------------------------------------------- mappa degli enti bersaglio
MESI_IT = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]
_PICCOLE = {"di", "del", "della", "dei", "degli", "delle", "e", "per", "la", "il", "lo", "le", "in", "a", "al", "alla", "da", "d", "l"}
_SIGLE = {"ULSS", "ASL", "ATER", "ASP", "AUSL", "ASST", "ATS", "ANAS", "RFI", "ARPA", "INPS", "INAIL", "ATC", "ACER", "IACP", "ASM", "AMA", "ASL", "SPA", "SRL"}


def titolo_ente(s):
    out = []
    for i, w in enumerate((s or "").split()):
        lw = w.lower()
        if w.upper() in _SIGLE or (len(w) <= 4 and "." in w):
            out.append(w.upper())
        elif i and lw in _PICCOLE:
            out.append(lw)
        else:
            out.append("'".join(x[:1].upper() + x[1:] for x in lw.split("'")))
    return " ".join(out)


def _web():
    if "w" not in _IND:
        try:
            _IND["w"] = json.load(gzip.open("indici/enti_web.json.gz", "rt"))
        except Exception:
            _IND["w"] = {}
        try:
            _IND["m"] = json.load(gzip.open("indici/mappa_enti.json.gz", "rt"))["regioni"]
        except Exception:
            _IND["m"] = {}
    return _IND["w"], _IND["m"]


def enti_bersaglio(reg, cats, n=40):
    """Enti della regione che affidano lavori delle categorie date senza bando (diretti o su invito)."""
    W, M = _web()
    chiavi = []
    for r in re.split(r"[,;/]+", reg or ""):
        k = _nome(r).replace(" ", "")
        if not k:
            continue
        chiavi += [x for x in M if _nome(x).replace(" ", "") == k]
        if "TRENTINO" in k:
            chiavi += [x for x in M if "TRENTO" in x or "BOLZANO" in x]
    tot = {}
    for ch in chiavi:
        for c in cats:
            for e in M[ch].get(c.replace(" ", ""), []):
                t = tot.setdefault(e["cf"], {**e, "cats": [], "dir": 0, "neg": 0, "val": 0, "imp": 0, "conv": 0, "top": 0})
                t["cats"].append(c.replace(" ", ""))
                for f in ("dir", "neg", "val", "imp", "conv"):
                    t[f] += e.get(f) or 0
                t["top"] = max(t["top"], e.get("top") or 0)
                if e.get("inv") and (e.get("neg") or 0) > t.get("_nm", 0):   # inviti e offerte tipici: dalla categoria con più gare su invito
                    t["_nm"], t["inv"], t["off"] = e["neg"], e["inv"], e.get("off")
    out = sorted(tot.values(), key=lambda e: -(e["dir"] + e["neg"]))[:n]
    for e in out:
        w = W.get(_nome(e["ente"])) or {}
        e["piatt"], e["elenchi"] = w.get("piatt"), w.get("elenchi") or []
    return out


def frase_inviti(e):
    """Quante imprese invita di solito e quante offrono davvero (gare su invito, dati ANAC)."""
    if not e.get("inv") or not e.get("neg"):
        return ""
    t = f"su invito di solito {int(e['inv'])} imprese invitate"
    if e.get("off"):
        t += f", {int(e['off'])} {'offre' if int(e['off']) == 1 else 'offrono'}"
    return t


def frase_rotazione(e):
    if not e.get("conv"):
        return ""
    quota = (e.get("top") or 0) / e["conv"]
    if quota >= 0.4:
        return f"un'impresa ha preso il {round(quota * 100)}% dei lavori"
    return f"{e['imp']} imprese diverse, nessuna domina" if quota < 0.2 else f"{e['imp']} imprese diverse"


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def url_mappa(reg, cats):
    return f"{SITE}g/enti/{slug(reg)}-{slug('-'.join(c.replace(' ', '') for c in cats) or 'tutte')}.html"


def sezione_enti(u):
    """Blocco email: gli enti della tua regione che affidano i tuoi lavori senza bando."""
    reg = u["regione"]
    if reg.lower() in ("tutta italia", ""):
        return ""
    cats = [c for c in u["soa"] if c != "ALTRA"][:4] or ["OG 1", "OG 3"]
    enti = enti_bersaglio(reg, cats, 5)
    if not enti:
        return ""
    righe = ""
    for e in enti:
        extra = []
        if e["elenchi"]:
            extra.append(f'<a href="{html.escape(e["elenchi"][0]["link"] or SITE)}" style="color:#1f9d55;font-weight:600;text-decoration:none">Elenco imprese ›</a>')
        if e["piatt"]:
            extra.append(f'<a href="{html.escape(e["piatt"])}" style="color:{BLU};font-weight:600;text-decoration:none">Piattaforma gare ›</a>')
        extra.append(f'<a href="{html.escape(url_segui(e["cf"], e["ente"], off=True))}" style="color:{INK3};text-decoration:none">Non seguire</a>')
        mese = f" · più attivo a {MESI_IT[int(e['mese']) - 1]}" if e.get("mese") else ""
        righe += f"""<tr><td style="padding:12px 0;border-top:1px solid #f0f0f3">
<div style="font-size:14px;font-weight:650;color:{INK}">{html.escape(titolo_ente(e['ente']))} <span style="font-weight:400;color:{INK3};font-size:12px">{html.escape(titolo_ente(e.get('prov') or ''))}</span></div>
<div style="font-size:13px;color:{INK2};margin-top:3px">{e['dir'] + e['neg']} lavori senza bando in 3 anni ({e['dir']} diretti, {e['neg']} su invito){(' · ' + html.escape(frase_inviti(e))) if frase_inviti(e) else ''} · {html.escape(frase_rotazione(e))}{mese}</div>
<div style="font-size:13px;margin-top:5px">{' &nbsp;·&nbsp; '.join(extra)}</div></td></tr>"""
    return titolo_sezione("Enti da conoscere", "Chi affida i tuoi lavori senza bando",
                          f"{', '.join(c.replace(' ', '') for c in cats)} in {reg}, ultimi 3 anni. Farsi conoscere da questi enti è la strada per essere invitati.") + f"""
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:4px 22px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{righe}</table>
<div style="font-size:12px;color:{INK2};margin-top:10px;line-height:1.45">Segui già i 15 enti principali della tua zona: ogni mattina ti diciamo cosa hanno fatto. Vuoi seguirne altri? Aprili dalla mappa completa.</div>
<div style="margin-top:10px"><a href="{url_mappa(reg, cats)}" style="font-size:14px;font-weight:600;color:{BLU};text-decoration:none">▸ Vedi tutti gli enti della tua zona</a></div>
</td></tr></table>"""


def pagina_mappa(reg, cats):
    enti = enti_bersaglio(reg, cats, 40)
    e = html.escape
    cs = ", ".join(c.replace(" ", "") for c in cats)
    righe = "".join(f"""<tr><td><b>{e(titolo_ente(x['ente']))}</b><small>{e(titolo_ente(x.get('prov') or ''))}</small></td>
<td style="text-align:right"><b>{x['dir'] + x['neg']}</b><small>{x['dir']} diretti · {x['neg']} su invito</small>{('<small>' + e(frase_inviti(x)) + '</small>') if frase_inviti(x) else ''}</td>
<td style="text-align:right">{euro(x['val']) if x.get('val') else '—'}</td>
<td>{e(frase_rotazione(x))}{('<small>più attivo a ' + MESI_IT[int(x['mese']) - 1] + '</small>') if x.get('mese') else ''}</td>
<td>{('<a href="' + e(x['elenchi'][0]['link'] or SITE) + '">Elenco imprese</a><br>') if x['elenchi'] else ''}{('<a href="' + e(x['piatt']) + '">Piattaforma gare</a>') if x['piatt'] else ''}</td></tr>""" for x in enti)
    return f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">{ICONE}<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Enti che affidano lavori {e(cs)} in {e(reg)} · GaraPronta</title><meta name="robots" content="noindex">
<link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,400..700&display=swap" rel="stylesheet">
<style>body{{margin:0;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#1d1d1f;background:#f5f5f7;line-height:1.5}}
.w{{max-width:980px;margin:0 auto;padding:0 18px 50px}} header{{padding:22px 0}} header a{{font-weight:650;color:#1d1d1f;text-decoration:none}}
.card{{background:#fff;border:1px solid #e5e5ea;border-radius:26px;padding:26px;margin-bottom:16px;overflow-x:auto}} h1{{font-size:30px;letter-spacing:-.03em;line-height:1.15;margin:0 0 8px}}
p{{color:#6e6e73;margin:0 0 6px}} table{{width:100%;border-collapse:collapse;min-width:720px}} th{{text-align:left;font-size:12px;color:#86868b;font-weight:500;padding:8px 10px 8px 0}}
td{{font-size:14px;padding:11px 10px 11px 0;border-top:1px solid #f0f0f3;vertical-align:top}} small{{display:block;color:#86868b;font-size:12px}} a{{color:#007aff;font-weight:600;text-decoration:none}}
.f{{font-size:12px;color:#86868b;text-align:center}}</style></head><body><div class="w">
<header><a href="{SITE}">{LOGO}GaraPronta</a></header>
<div class="card"><h1>Chi affida lavori {e(cs)} senza bando in {e(reg)}</h1>
<p>Gli enti che negli ultimi 3 anni hanno affidato più lavori di queste categorie con affidamento diretto o con procedura negoziata su invito. Sotto i 150.000 € l'ente sceglie l'impresa e deve ruotare gli inviti: iscriversi ai loro elenchi e alle loro piattaforme è il modo per essere chiamati.</p></div>
<div class="card"><table><tr><th>Ente</th><th style="text-align:right">Lavori senza bando</th><th style="text-align:right">Valore</th><th>Rotazione</th><th>Dove iscriversi</th></tr>{righe}</table></div>
<p class="f">Fonte: Banca dati nazionale dei contratti pubblici (ANAC, CC BY-SA 4.0), anni {anni_txt()}, e avvisi della Piattaforma di pubblicità legale ANAC. · <a href="{SITE}privacy.html" style="color:#86868b;font-weight:400">Privacy</a></p>
</div></body></html>"""


def scrivi_mappe(utenti):
    os.makedirs("g/enti", exist_ok=True)
    fatti = set()
    for u in utenti:
        reg = u["regione"]
        if reg.lower() in ("tutta italia", ""):
            continue
        cats = [c for c in u["soa"] if c != "ALTRA"][:4] or ["OG 1", "OG 3"]
        path = url_mappa(reg, cats).replace(SITE, "")
        if path not in fatti:
            with open(path, "w", encoding="utf-8") as f:
                f.write(pagina_mappa(reg, cats))
            fatti.add(path)
    return len(fatti)


# ---------------------------------------------------------------- trova partner (attestazioni SOA ANAC)
def _partner_idx():
    if "p" not in _IND:
        try:
            _IND["p"] = json.load(gzip.open("indici/partner.json.gz", "rt"))["province"]
        except Exception:
            _IND["p"] = {}
    return _IND["p"]


def prevalente(it):
    """Categoria prevalente: prima quella scritta nei documenti di gara (tools/soglia_anomalia.py), purché sia tra le
    categorie ANAC della gara; altrimenti, nei dati PVL l'ordine non è garantito e le OG sono quasi sempre la prevalente."""
    cats = it.get("cat") or []
    # con due o più importi letti nei documenti non c'è da scegliere: la prevalente è quella di importo più alto
    if len(cats) > 1 and (it.get("cig") or "") in RESOCONTI:
        ps = prevalente_scritta(it)
        if ps and any(c.replace(" ", "") == ps for c in cats):
            return next(c for c in cats if c.replace(" ", "") == ps)
        imp = {c: x[1] for c, x in classi_analisi(it).items() if x[1]}
        if len(imp) > 1:
            m = max(imp, key=imp.get)
            if any(c.replace(" ", "") == m for c in cats):
                return next(c for c in cats if c.replace(" ", "") == m)
    doc = (soglia_anomalia(it.get("cig")) or {}).get("prevalente")
    if doc and any(c.replace(" ", "") == doc for c in cats):
        return next(c for c in cats if c.replace(" ", "") == doc)
    return next((c for c in cats if c.replace(" ", "").startswith("OG")), cats[0] if cats else None)


def provincia_ente(a):
    R, E = _indici()
    e = E.get(_nome(a.get("ente")))
    return e["prov"] if e else None


def partner_per(a, cat, n=5):
    """Imprese con SOA valida nella categoria, nella provincia dell'ente (poi nella regione), ordinate per gare vinte."""
    P = _partner_idx()
    c = cat.replace(" ", "")
    prov = provincia_ente(a)
    out = list((P.get(prov) or {}).get(c, [])) if prov else []
    if len(out) < n and prov:
        reg = _COMUNI.get(_norm(prov))
        altri = [x for pv, cats in P.items() if pv != prov and _COMUNI.get(_norm(pv)) == reg for x in cats.get(c, [])]
        out += sorted(altri, key=lambda x: (-x["vc"], -x["v"]))
    out = [x for x in out if (x.get("cf") or "").upper() not in RIMOZIONI and (x.get("nome") or "").upper() not in RIMOZIONI]
    return out[:n], prov


# ---------------------------------------------------------------- segui i tuoi enti
def url_segui(cf, nome, off=False):
    from urllib.parse import quote
    return f"{SITE}segui.html?{'off' if off else 'cf'}={cf}&n={quote(titolo_ente(nome))}"


def seguiti(u):
    """Enti seguiti: quelli scelti con 'Segui' + i 15 principali della mappa (tolti quelli smessi)."""
    cf = list(dict.fromkeys(u.get("enti") or []))
    if u["regione"].lower() not in ("tutta italia", ""):
        cats = [c for c in u["soa"] if c != "ALTRA"][:4] or ["OG 1", "OG 3"]
        cf += [e["cf"] for e in enti_bersaglio(u["regione"], cats, 15)]
    no = set(u.get("no_enti") or [])
    return [x for x in dict.fromkeys(cf) if x not in no]


def movimenti_enti(avvisi, u):
    """Cosa hanno fatto ieri gli enti seguiti: affidamenti, inviti, bandi, elenchi, preinformazioni, esiti (solo lavori)."""
    R, E = _indici()
    mio = set(seguiti(u))
    if not mio:
        return []
    out = []
    for a in avvisi:
        if a.get("tipo") != "avviso":
            continue
        e = E.get(_nome(a.get("ente")))
        if not e or e["cf"] not in mio or a["tipologia"] in ("MODIFICHE_CONTRATTUALI", "AFFIDAMENTI_IN_HOUSE", "SISTEMI_DI_QUALIFICAZIONE"):
            continue
        for it in a.get("items") or [{}]:
            if (it.get("natura") or "").lower() != "lavori" and a["tipologia"] not in ("ELENCHI_OPERATORI_ECONOMICI",):
                continue
            out.append((a, it, e["cf"]))
            break
    ordine = {"ELENCHI_OPERATORI_ECONOMICI": 0, "INDAGINI_DI_MERCATO_SOTTO_SOGLIA": 1, "AVVISI_DI_PRE-INFORMAZIONE_INDITTIVI": 2,
              "AVVISI_DI_PRE-INFORMAZIONE_INFORMATIVI": 2, "BANDI": 3, "AFFIDAMENTI_DIRETTI_SOTTO_SOGLIA": 4, "RISULTATI": 5}
    return sorted(out, key=lambda x: (ordine.get(x[0]["tipologia"], 9), -(x[1].get("valore") or 0)))


ETICHETTE = {
    "ELENCHI_OPERATORI_ECONOMICI": ("Elenco imprese aperto", "#1f9d55", "#e7f6ee"),
    "INDAGINI_DI_MERCATO_SOTTO_SOGLIA": ("Cerca imprese da invitare", BLU, "#e8f1ff"),
    "AVVISI_DI_PRE-INFORMAZIONE_INDITTIVI": ("Gara in arrivo", "#7c3aed", "#f1eafe"),
    "AVVISI_DI_PRE-INFORMAZIONE_INFORMATIVI": ("Gara in arrivo", "#7c3aed", "#f1eafe"),
    "BANDI": ("Nuova gara", INK, "#f0f0f3"),
    "AFFIDAMENTI_DIRETTI_SOTTO_SOGLIA": ("Affidato senza gara", "#c2410c", "#fdeee6"),
    "RISULTATI": ("Esito", INK2, "#f0f0f3"),
}


def link_segui(a):
    """'+ Segui' accanto all'ente nell'email, se l'iscritto non lo segue già."""
    R, E = _indici()
    e = E.get(_nome(a.get("ente")))
    if not e or e["cf"] in (PER_ISCRITTO_EXTRA.get("seguiti") or set()):
        return ""
    return f' · <a href="{html.escape(url_segui(e["cf"], a.get("ente")))}" style="color:{BLU};text-decoration:none;font-weight:600">+ Segui</a>'


def sezione_miei_enti(mov):
    if not mov:
        return ""
    righe = ""
    for a, it, cf in mov[:10]:
        et, fg, bg = ETICHETTE.get(a["tipologia"], ("Avviso", INK2, "#f0f0f3"))
        t = html.escape(pulito(a.get("titolo") or it.get("descr") or ""))
        imp = ", ".join(imprese(it))
        nota = ""
        if a["tipologia"] == "AFFIDAMENTI_DIRETTI_SOTTO_SOGLIA" and imp:
            nota = (f'<div style="font-size:12px;color:{INK2};margin-top:4px">Affidato a <b>{html.escape(imp)}</b>. '
                    f'Per la rotazione, il prossimo affidamento simile dovrà andare a un\'altra impresa: fatti trovare pronto.</div>')
        elif a["tipologia"] == "RISULTATI" and imp:
            rb = ribasso(it)
            nota = f'<div style="font-size:12px;color:{INK2};margin-top:4px">Vinto da <b>{html.escape(imp)}</b>{(" con il " + virgola(rb) + "% di ribasso") if rb is not None else ""}.</div>'
        link = html.escape(url_scheda(it) if a["tipologia"] in ("BANDI", "INDAGINI_DI_MERCATO_SOTTO_SOGLIA") and it.get("cig") else (a.get("link") or SITE))
        righe += f"""<tr><td style="padding:12px 0;border-top:1px solid #f0f0f3">
<div>{pill(et, fg, bg)} <span style="font-size:12px;color:{INK3}">{html.escape(a.get('ente') or '')}</span></div>
<div style="font-size:14px;color:{INK};margin-top:6px;line-height:1.35"><a href="{link}" style="color:{INK};text-decoration:none">{t}</a>
{(' · <b>' + euro(it.get('valore')) + '</b>') if it.get('valore') else ''}</div>{nota}</td></tr>"""
    return titolo_sezione("I tuoi enti", f"Cosa hanno fatto ieri i tuoi enti", "Gli enti che segui: quelli della tua mappa e quelli che hai scelto con «Segui».") + f"""
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:2px solid {BLU}"><tr><td style="padding:4px 22px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{righe}</table></td></tr></table>"""


def aggiorna_seguiti(key):
    """Legge da Brevo i clic su 'Segui' / 'Smetti' nelle email e aggiorna gli attributi ENTI / ENTI_NO dei contatti."""
    from urllib.parse import urlparse, parse_qs
    for nome in ("ENTI", "ENTI_NO"):
        try:
            http_json(f"{BREVO}/contacts/attributes/normal/{nome}", data={"type": "text"}, headers={"api-key": key}, method="POST")
        except Exception:
            pass
    try:
        ev = http_json(f"{BREVO}/smtp/statistics/events?event=clicks&days=3&limit=2500&sort=asc", headers={"api-key": key}).get("events") or []
    except Exception as e:
        print("Clic Brevo non leggibili:", e)
        return 0
    cambi = {}
    for x in ev:
        link = x.get("link") or ""
        if "segui.html" not in link:
            continue
        q = parse_qs(urlparse(link).query)
        em = x.get("email")
        if q.get("cf"):
            cambi.setdefault(em, []).append(("+", q["cf"][0]))
        elif q.get("off"):
            cambi.setdefault(em, []).append(("-", q["off"][0]))
    for em, ops in cambi.items():
        try:
            c = http_json(f"{BREVO}/contacts/{urllib.parse.quote(em)}", headers={"api-key": key})
            at = c.get("attributes") or {}
            si = [x for x in (at.get("ENTI") or "").split(",") if x]
            no = [x for x in (at.get("ENTI_NO") or "").split(",") if x]
            for op, cf in ops:
                if op == "+":
                    si = list(dict.fromkeys(si + [cf])); no = [x for x in no if x != cf]
                else:
                    no = list(dict.fromkeys(no + [cf])); si = [x for x in si if x != cf]
            http_json(f"{BREVO}/contacts/{urllib.parse.quote(em)}", data={"attributes": {"ENTI": ",".join(si), "ENTI_NO": ",".join(no)}},
                      headers={"api-key": key}, method="PUT")
        except Exception as e:
            print("  aggiornamento enti non riuscito per", em, e)
    return len(cambi)


# ---------------------------------------------------------------- prima di decidere il ribasso
# Le spese generali e l'utile sono dati dell'impresa: non li ipotizziamo (decisione del 21/12/2026). La scheda dà solo i fatti
# letti dai documenti che servono all'impresa per fare i suoi conti: quota soggetta a ribasso, manodopera, prezzi del progetto.
def resta(st, ac):
    """Fatti per il riquadro 'Prima di decidere il ribasso' (nessuna ipotesi sui costi dell'impresa)."""
    ag = (ac or {}).get("aggiornato") or {}
    if ag.get("diff") is not None and ag.get("coperto", 0) >= 50:
        d, cop, verificato = ag["diff"], ag.get("coperto"), True
    else:
        cf_ = (ac or {}).get("confronto") or {}
        d, cop, verificato = (cf_.get("diff") if cf_ else None), (cf_.get("coperto") if cf_ else None), bool(cf_)
    md = (ac or {}).get("manodopera") or {}
    return {"diff": d, "coperto": cop, "verificato": verificato, "q_fissa": md.get("quota", 0.0), "euro_mano": md.get("importo")}


def _righe_resta(r):
    out = []
    if r["q_fissa"]:
        em = f" ({euro(r['euro_mano'])})" if r.get("euro_mano") else ""
        out.append(f"Costi della manodopera{em}: {virgola(r['q_fissa'])}% dei lavori. Per l'art. 41, comma 14, del codice sono scorporati "
                   f"dall'importo soggetto a ribasso, quindi il tuo ribasso pesa sul {virgola(round(100 - r['q_fissa'], 1))}% dei lavori; "
                   f"puoi comunque dimostrare un costo più basso grazie a un'organizzazione aziendale più efficiente. "
                   f"Controlla nei punti da chiarire se i documenti di questa gara dicono cose diverse.")
    if r["diff"] is not None and r["verificato"]:
        d = r["diff"]
        verso = "in linea con" if abs(d) < 1 else (f"il {virgola(round(abs(d), 1))}% {'sotto' if d < 0 else 'sopra'}")
        cop = f", confronto fatto su{'ll' if str(round(r['coperto'])).startswith(('8','11')) else 'l'}{"'" if str(round(r['coperto'])).startswith(('8','11')) else ' '}{virgola(round(r['coperto']))}% dell'importo" if r.get("coperto") else ""
        out.append(f"Prezzi del progetto: {verso} il prezzario in vigore{cop}. Con prezzi sotto prezzario lo stesso ribasso ti lascia meno margine.")
    return out


MOSTRA_CURVA = False   # 21/12/2026: niente "ribasso consigliato" né "vinci X volte su 100": solo i dati delle gare simili


def _frase_curva(r):
    """Una frase sui fatti della curva, prima che l'impresa metta il suo limite (anche per l'email)."""
    if not r:
        return ""
    if r["tipo"] == "senza":
        if r.get("r50") is None:
            return ""
        t = f"Nelle gare simili, offrendo {virgola(r['r50'])}% avresti vinto 1 volta su 2"
        return t + (f", offrendo {virgola(r['r75'])}% 3 volte su 4." if r.get("r75") is not None else ".")
    if not r.get("pmax"):
        return "Con l'esclusione automatica, nelle gare simili nessun ribasso ha vinto in modo ricorrente: è quasi un sorteggio."
    if r["a"] - r["da"] > 2:
        return (f"Con l'esclusione automatica, da {virgola(r['da'])}% in su avresti vinto circa {r['pmax']} volte su 100: "
                f"ribassare di più non le aumenta.")
    dove = (f"intorno al {virgola(r['da'])}%" if r["a"] - r["da"] < 0.2 else f"tra {virgola(r['da'])}% e {virgola(r['a'])}%")
    t = (f"Con l'esclusione automatica, si vince più spesso {dove}: circa {r['pmax']} volte su 100. Più su rischi l'esclusione.")
    if r["pmax"] <= 12:
        t += " Qui la gara è quasi un sorteggio: non serve limare i decimali, conta partecipare a più gare così."
    return t


def pag_curva(st, it=None, ac=None):
    """Ribasso consigliato: curva 'a questo ribasso vinci X volte su 100' (tools/test_curva) con cursore, valore del contratto
    e limite dell'impresa. Il limite lo mette l'impresa: noi non ipotizziamo costi né spese generali."""
    if not MOSTRA_CURVA:
        return ""
    cv = (st or {}).get("curva") or {}
    if not cv.get("d"):
        return ""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ribassi as _RB
    C = _RB.dati_curva_js()
    if not C:
        return ""
    valore = (it or {}).get("valore") or 0
    mo = ((ac or {}).get("manodopera") or {}).get("importo") or 0
    si = ((ac or {}).get("sicurezza") or {}).get("importo") or 0
    fuori = [x for x, v in (("manodopera", mo), ("sicurezza", si)) if v]
    nota_val = ("" if not valore else
                f"Valore del contratto: importo a base di gara {euro(valore)}"
                + (f", con {' e '.join(fuori)} fuori dal ribasso" if fuori else "; manodopera e sicurezza non trovate nei documenti, il calcolo le considera ribassate")
                + ".")
    ea = cv.get("ea")
    fr_si, fr_no = _frase_curva(cv.get("si")), _frase_curva(cv.get("no"))
    fatti = fr_si if ea == "si" else fr_no if ea == "no" else ""
    dati = json.dumps({"d": cv["d"], "C": C, "ea": ea, "val": valore, "mo": mo, "si": si, "fsi": fr_si, "fno": fr_no,
                       "rsi": (cv.get("si") or {}).get("migliore"), "rno": (cv.get("no") or {}).get("r50")}, separators=(",", ":"))
    scelta = ("" if ea in ("si", "no") else
              '<p class="uff" style="margin-top:8px">I documenti letti non dicono se si applica l\'esclusione automatica delle offerte anomale. '
              'Controlla nel disciplinare e scegli: <button type="button" class="gpb" data-e="si">Sì, c\'è</button> '
              '<button type="button" class="gpb" data-e="no">No</button></p>')
    return f"""<div id="gpcurva" style="margin-top:10px;padding:14px;border:1px solid #e5e5ea;border-radius:14px">
<p class="uff" id="gpfatti" style="margin-top:0">{html.escape(fatti)}</p>{scelta}
<div style="display:flex;gap:8px;margin-top:12px">
<div class="gpt"><div class="gpl">Se offri</div><div class="gpv" id="gprv"></div></div>
<div class="gpt" style="flex:.9"><div class="gpl">Vinci</div><div class="gpv" id="gpvv"></div><div class="gps">su 100</div></div>
<div class="gpt" id="gptc" style="flex:1.35"><div class="gpl">Contratto</div><div class="gpv" id="gpcv" style="font-size:17px;margin-top:3px"></div></div></div>
<svg id="gpsvg" viewBox="0 0 340 210" style="width:100%;height:auto;display:block;margin-top:10px;touch-action:none;cursor:ew-resize"></svg>
<div id="gpleg" style="display:flex;gap:14px;justify-content:center;font-size:12px;color:#6e6e73;margin-top:2px"><span><i style="display:inline-block;width:10px;height:10px;border-radius:3px;background:#34c759;opacity:.35;margin-right:5px"></i>si vince più spesso</span><span id="gplr"><i style="display:inline-block;width:10px;height:10px;border-radius:3px;background:#ff3b30;opacity:.2;margin-right:5px"></i>rischi l’esclusione</span></div>
<input id="gpsl" type="range" step="0.01" style="width:calc(100% - 15%);margin:0 2.5% 0 12.5%;display:block" aria-label="Ribasso da provare">
<div id="gpout" style="margin-top:4px;font-size:12px;color:#86868b;text-align:center">Trascina sul grafico o sul cursore per provare un ribasso</div>
<p class="uff" style="margin-top:14px"><b>Fino a che ribasso puoi arrivare?</b> Lo decidi tu, in base ai tuoi costi e al margine che vuoi.<br>
<input id="gplim" type="number" inputmode="decimal" step="0.01" min="0" max="60" placeholder="es. 25" style="font-size:17px;padding:8px 10px;width:120px;border:1px solid #c7c7cc;border-radius:10px;margin-top:6px"> %</p>
<div id="gpcons" style="display:none;margin-top:10px;background:#eef5ff;border-radius:12px;padding:12px">
<div style="font-size:13px;color:#555">Ribasso consigliato</div><div class="imp" id="gpcr" style="margin:2px 0"></div><div class="uff" id="gpct"></div></div>
<style>#gpcurva .gpt{{flex:1;background:#f5f5f7;border-radius:12px;padding:8px 9px;min-width:0}}#gpcurva .gpl{{font-size:11px;color:#86868b;text-transform:uppercase;letter-spacing:.04em}}#gpcurva .gpv{{font-size:20px;font-weight:700;color:#1d1d1f;white-space:nowrap;letter-spacing:-.02em}}#gpcurva .gps{{font-size:11px;color:#86868b}}#gpcurva .gpb{{font-size:15px;padding:6px 12px;border:1px solid #007aff;border-radius:99px;background:#fff;color:#007aff;margin:4px 4px 0 0}}</style>
<p class="f" style="text-align:left;margin-top:8px">“Vinci X volte su 100”: su 100 gare come questa (gare gemelle già aggiudicate), quante volte quel ribasso avrebbe vinto. Calcolo verificato sullo storico: sulle gare mai usate per costruirlo sbaglia di 1-3 punti. {html.escape(nota_val)} Indicazione basata sullo storico, non garanzia di vittoria.</p>
<noscript><p class="uff">Per usare il calcolo serve JavaScript attivo.</p></noscript>
<script>(function(){{var D={dati};var C=D.C,E=D.ea;
function ip(x,xs,ys){{if(x<=xs[0])return ys[0];if(x>=xs[xs.length-1])return(xs[xs.length-1]==1&&ys[ys.length-1]>0.9)?1:ys[ys.length-1];for(var i=1;i<xs.length;i++)if(x<=xs[i]){{var t=(x-xs[i-1])/(xs[i]-xs[i-1]);return ys[i-1]+t*(ys[i]-ys[i-1]);}}return ys[ys.length-1];}}
function cdf(d,r){{var t=0,s=0;d.forEach(function(x){{t+=x[1];if(x[0]<r)s+=x[1];else if(x[0]==r)s+=x[1]/2;}});return t?s/t:0;}}
function P(r,ex){{var d=D.d;if(!ex)return ip(cdf(d,r),C.nodi,C.pit_tutte);var no=d.filter(function(x){{return x[2];}}),d4=no.filter(function(x){{return x[2]<5;}}),d5=no.filter(function(x){{return x[2]>=5;}});
var tn=0;no.forEach(function(x){{tn+=x[1];}});tn=tn||1;var t4=0;d4.forEach(function(x){{t4+=x[1];}});var p4=t4/tn;
var a=d4.length?ip(cdf(d4.length>=5?d4:d,r),C.nodi,C.pit_meno5):0,b=0;
if(d5.length){{var t5=0;d5.forEach(function(x){{t5+=x[1];}});d5.forEach(function(x){{if(r>x[0]){{var g=C.gap[x[2]<15?"1":x[2]<50?"2":"3"],c=0;g.forEach(function(v){{if(v>r-x[0])c++;}});b+=x[1]/t5*c/g.length;}}}});b=ip(b,C.iso_x,C.iso_y);}}
return p4*a+(1-p4)*b;}}
var xs=D.d.map(function(x){{return x[0];}}),lo=Math.max(0,Math.floor(Math.min.apply(null,xs)-3)),hi=Math.min(60,Math.ceil(Math.max.apply(null,xs)+3));
function v(n){{return String(n).replace(".",",");}}function eur(x){{return x.toLocaleString("it-IT",{{style:"currency",currency:"EUR",maximumFractionDigits:0}});}}
function val(r){{if(!D.val)return"";var f=D.mo+D.si,s=Math.max(0,D.val-f);return eur(s*(1-r/100)+f);}}
function su(p){{var n=Math.round(100*p);return n<1?"meno di 1 volta su 100":n==1?"1 volta su 100":n+" volte su 100";}}
var sl=document.getElementById("gpsl"),lim=document.getElementById("gplim");sl.min=lo;sl.max=hi;function parti(){{var r=E=="si"?D.rsi:E=="no"?D.rno:null;sl.value=(r!=null?r:(lo+hi)/2).toFixed(2);}}parti();
function ex(){{return E=="si";}}
function grid(top){{var g=[];for(var r=lo;r<=top+1e-9;r+=0.05)g.push(Math.round(r*100)/100);return g;}}
var cache={{}};function curva(){{var k=String(E);if(!cache[k]){{var g=grid(hi),ps=g.map(function(x){{return P(x,ex());}}),sm=ps.map(function(p,i){{var t=0,n=0;for(var j=Math.max(0,i-1);j<=Math.min(ps.length-1,i+1);j++){{t+=ps[j];n++;}}return t/n;}});cache[k]={{g:g,ps:ps,sm:sm,m:Math.max.apply(null,ps)}};}}return cache[k];}}
var X0=42,X1=330,Y0=172,Y1=14;function xp(r){{return X0+(X1-X0)*(r-lo)/(hi-lo);}}
function disegna(r){{var s=document.getElementById("gpsvg"),c=curva(),g=c.g,m=c.m,top=m<=0.1?0.1:m<=0.2?0.2:m<=0.4?0.4:m<=0.6?0.6:1,st=top<=0.1?0.02:top<=0.2?0.05:top<=0.4?0.1:0.2;
function yp(p){{return Y0-(Y0-Y1)*Math.min(p,top)/top;}}var h="",L=parseFloat(String(lim.value).replace(",","."));
for(var t=0;t<=top+1e-9;t+=st){{h+='<line x1="'+X0+'" x2="'+X1+'" y1="'+yp(t)+'" y2="'+yp(t)+'" stroke="#ececf0"/><text x="'+(X0-6)+'" y="'+(yp(t)+3)+'" font-size="9" fill="#86868b" text-anchor="end">'+Math.round(t*100)+'</text>';}}
var span=hi-lo,xs=span<=12?2:span<=25?5:10;for(var x=Math.ceil(lo/xs)*xs;x<=hi;x+=xs)h+='<text x="'+xp(x)+'" y="'+(Y0+14)+'" font-size="9" fill="#86868b" text-anchor="middle">'+x+'%</text>';
if(ex()&&m>0){{var a=-1,b=-1;for(var i=0;i<g.length;i++)if(c.ps[i]>=0.95*m){{if(a<0)a=i;b=i;}}else if(a>=0&&b>=0&&i>b+1)break;
h+='<rect x="'+(xp(g[a])-(xp(g[b])-xp(g[a])<6?3:0))+'" y="'+Y1+'" width="'+Math.max(6,xp(g[b])-xp(g[a]))+'" height="'+(Y0-Y1)+'" fill="#34c759" opacity=".13"/>';
var z=-1;for(var i=b;i<g.length;i++)if(c.ps[i]<0.5*m){{z=i;break;}}document.getElementById("gplr").style.display=(z>0&&xp(g[z])<X1-20)?"inline":"none";if(z>0&&xp(g[z])<X1-20)h+='<rect x="'+xp(g[z])+'" y="'+Y1+'" width="'+(X1-xp(g[z]))+'" height="'+(Y0-Y1)+'" fill="#ff3b30" opacity=".07"/>';}}
var pts=g.map(function(x,i){{return xp(x).toFixed(1)+","+yp(c.sm[i]).toFixed(1);}});
h+='<defs><linearGradient id="gpg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#007aff" stop-opacity=".28"/><stop offset="1" stop-color="#007aff" stop-opacity="0"/></linearGradient></defs>';
h+='<polygon fill="url(#gpg)" points="'+X0+','+Y0+' '+pts.join(" ")+' '+X1+','+Y0+'"/><polyline fill="none" stroke="#007aff" stroke-width="2.2" stroke-linejoin="round" points="'+pts.join(" ")+'"/>';
h+='<line x1="'+X0+'" x2="'+X1+'" y1="'+Y0+'" y2="'+Y0+'" stroke="#c7c7cc"/>';
if(L>=lo&&L<=hi)h+='<line x1="'+xp(L)+'" x2="'+xp(L)+'" y1="'+Y1+'" y2="'+Y0+'" stroke="#ff9500" stroke-width="1.5" stroke-dasharray="4 3"/><text x="'+xp(L)+'" y="'+(Y0-4)+'" font-size="8.5" fill="#c76a00" text-anchor="'+(xp(L)>X1-40?"end":"start")+'" dx="'+(xp(L)>X1-40?-3:3)+'">il tuo limite</text>';
var i0=Math.max(0,Math.min(g.length-1,Math.round((r-lo)/0.05))),pr=P(r,ex()),cx=xp(r),cy=yp(pr),lab=(Math.round(100*pr)<1?"<1":Math.round(100*pr))+" su 100",bw=lab.length*5.6+14,bx=Math.max(X0,Math.min(X1-bw,cx-bw/2)),by=Math.max(2,cy-30);
h+='<line x1="'+cx+'" x2="'+cx+'" y1="'+Y1+'" y2="'+Y0+'" stroke="#1d1d1f" stroke-width="1" opacity=".5"/><circle cx="'+cx+'" cy="'+cy+'" r="5" fill="#fff" stroke="#007aff" stroke-width="2.5"/>';
h+='<rect x="'+bx+'" y="'+by+'" width="'+bw+'" height="18" rx="9" fill="#1d1d1f"/><text x="'+(bx+bw/2)+'" y="'+(by+12.5)+'" font-size="10" font-weight="600" fill="#fff" text-anchor="middle">'+lab+'</text>';
h+='<text x="'+((X0+X1)/2)+'" y="'+(Y0+30)+'" font-size="9.5" fill="#86868b" text-anchor="middle">ribasso offerto</text><text x="10" y="'+((Y0+Y1)/2)+'" font-size="9.5" fill="#86868b" text-anchor="middle" transform="rotate(-90 10 '+((Y0+Y1)/2)+')">vinci, su 100 gare</text>';
s.innerHTML=h;}}
(function(){{var s=document.getElementById("gpsvg"),giu=false;function mv(e){{var b=s.getBoundingClientRect(),x=(e.clientX-b.left)/b.width*340,r=lo+(hi-lo)*(x-X0)/(X1-X0);r=Math.max(lo,Math.min(hi,r));sl.value=r.toFixed(2);agg();}}
s.addEventListener("pointerdown",function(e){{giu=true;s.setPointerCapture(e.pointerId);mv(e);}});s.addEventListener("pointermove",function(e){{if(giu)mv(e);}});s.addEventListener("pointerup",function(){{giu=false;}});}})();
var cambio=false;function agg(){{var r=parseFloat(sl.value);document.getElementById("gprv").textContent=v(r.toFixed(2))+"%";
if(!E){{document.getElementById("gpvv").textContent="—";document.getElementById("gpcv").textContent="—";document.getElementById("gpout").textContent="Scegli prima se c'è l'esclusione automatica.";document.getElementById("gpsvg").innerHTML="";return;}}
var n=Math.round(100*P(r,ex()));document.getElementById("gpvv").textContent=n<1?"<1":n;
if(D.val)document.getElementById("gpcv").textContent=val(r);else document.getElementById("gptc").style.display="none";
disegna(r);document.getElementById("gpleg").style.display=ex()?"flex":"none";var L=parseFloat(String(lim.value).replace(",",".")),box=document.getElementById("gpcons");
if(!E||isNaN(L)||L<=0){{box.style.display="none";cambio=false;return;}}var g=grid(Math.min(L,hi)),best=0;var ps=g.map(function(x){{var p=P(x,ex());if(p>best)best=p;return p;}});
var k=0;if(!ex())k=g.length-1;else for(var i=0;i<g.length;i++)if(ps[i]>=0.95*best){{k=i;break;}}box.style.display="block";if(cambio){{sl.value=g[k];cambio=false;agg();return;}}
document.getElementById("gpcr").textContent=v(g[k].toFixed(2))+"%";
document.getElementById("gpct").innerHTML=!ex()?("Senza esclusione automatica più ribassi e più vinci, quindi conviene arrivare fin dove puoi: avresti vinto <b>"+su(ps[k])+"</b>"+(D.val?" · contratto <b>"+val(g[k])+"</b>":"")+". Ogni punto in meno ti fa vincere meno spesso ma ti lascia più margine: guarda la curva qui sotto."):"Entro il tuo limite del "+v(L)+"%, è il ribasso più basso con cui avresti vinto più spesso: <b>"+su(ps[k])+"</b>"+(D.val?" · contratto <b>"+val(g[k])+"</b>":"")+"."+(g[k]<L-0.5&&ex()?" Fino al tuo limite, ribassare di più non aumenta le vittorie.":"")+extra(best);}}
function extra(best){{if(!ex())return"";var g=grid(hi),gb=0;var ps=g.map(function(x){{var p=P(x,true);if(p>gb)gb=p;return p;}});
if(gb<0.12)return" Anche col ribasso migliore la gara resta quasi un sorteggio.";
if(best<0.85*gb){{for(var i=0;i<g.length;i++)if(ps[i]>=0.95*gb)return" Il tuo limite ti tiene sotto la fascia buona: arrivando a "+v(g[i].toFixed(2))+"% avresti vinto "+su(ps[i])+(D.val?" (contratto "+val(g[i])+")":"")+". Se i tuoi costi lo permettono, valuta tu.";}}
return"";}}
document.querySelectorAll("#gpcurva .gpb").forEach(function(b){{b.onclick=function(){{E=b.getAttribute("data-e");document.getElementById("gpfatti").textContent=E=="si"?D.fsi:D.fno;document.querySelectorAll("#gpcurva .gpb").forEach(function(c){{c.style.fontWeight=c==b?"700":"400";}});parti();cambio=true;agg();}};}});
sl.oninput=agg;lim.oninput=function(){{cambio=true;agg();}};agg();}})();</script></div>"""


def pag_resta(st, ac):
    righe = _righe_resta(resta(st, ac))
    if not righe:
        return ""
    li = "".join(f"<li>{x}</li>" for x in righe)
    return f"""<h2>Prima di decidere il ribasso</h2><ul class="uff" style="padding-left:18px;margin:6px 0">{li}</ul>
<p class="f" style="text-align:left;margin-top:8px">Fino a che ribasso ti conviene arrivare dipende dai tuoi costi e dal margine che vuoi: lo decidi tu.</p>"""


def blocco_resta(r):
    """Email: i fatti, senza ipotesi sui costi dell'impresa."""
    righe = _righe_resta(r) if r else []
    if not righe:
        return ""
    return f"""<div style="margin-top:10px;background:#fbfbfd;border:1px solid #ececf0;border-radius:14px;padding:12px 14px">
<div style="font-size:12px;color:{INK2}">Prima di decidere il ribasso</div>
{"".join(f'<div style="font-size:12px;color:{INK};margin-top:4px">{x}</div>' for x in righe)}</div>"""


def virgola(x):
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    return str(x).replace(".", ",")


_SOGLIA = {}


def soglia_anomalia(cig):
    """Esclusione automatica e metodo della soglia letti dai documenti della gara (tools/soglia_anomalia.py)."""
    if "_" not in _SOGLIA:
        try:
            _SOGLIA.update(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "indici", "soglia_anomalia.json"))))
        except Exception:
            pass
        _SOGLIA["_"] = True
    return _SOGLIA.get(cig or "")


def testo_soglia(s):
    if not s:
        return ""
    if s.get("esclusione_automatica") == "no":
        return "I documenti dicono che NON si applica l'esclusione automatica delle offerte anomale: le offerte basse si verificano una per una."
    if s.get("esclusione_automatica") == "si":
        met = {"A": "con il metodo A", "B": "con il metodo B", "C": "con il metodo C", "sorteggio": "con un metodo sorteggiato in gara"}.get(s.get("metodo") or "", "")
        sr = f" (sconto di riferimento {virgola(s['sconto_riferimento'])}%)" if s.get("sconto_riferimento") else ""
        return (f"Esclusione automatica delle offerte anomale {met}{sr} (allegato II.2 del Codice), se arrivano almeno 5 offerte: "
                "vince l'offerta più alta che resta sotto la soglia, quindi offrire troppo fa escludere.").replace("  ", " ")
    return ""


def blocco_storico(st):
    """Riquadro nell'email: quanto ribassa chi vince da questo ente."""
    if not st:
        return ""
    dove = {"ente": "questo ente", "italia": "in Italia"}.get(st["livello"], st["dove"])
    a_, b_ = (st["lo80"], st["hi80"]) if st.get("lo80") is not None else (st["p25"], st["p75"])
    w1, w2 = max(2, min(98, round(a_ / 40 * 100))), max(4, min(100, round(b_ / 40 * 100)))
    off = f" · in media {round(st['off'])} offerte" if st.get("off") else ""
    return f"""<div style="margin-top:14px;background:#f5f5f7;border-radius:14px;padding:12px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td style="font-size:12px;color:{INK2}">{("Ribasso nelle " + str(st["gemelle"].get("n", 10)) + " gare più simili") if st.get("gemelle") else "Ribasso nelle gare simili"}</td>
<td align="right" style="font-size:15px;font-weight:700;color:{INK}">{virgola(st['med'])}%</td></tr></table>
<div style="position:relative;height:8px;background:#e3e3e8;border-radius:99px;margin:8px 0 6px">
<div style="margin-left:{w1}%;width:{max(3, w2 - w1)}%;height:8px;background:{BLU};border-radius:99px"></div></div>
<div style="font-size:11px;color:{INK3}">{("8 volte su 10 tra " + virgola(st['lo80']) + "% e " + virgola(st['hi80']) + "% · ") if st.get("lo80") is not None else ""}{riga_gemelle(st) if st.get("gemelle") else html.escape(st.get('descr', '')) + ', ' + anni_txt()} · metà vinte tra {virgola(st['p25'])}% e {virgola(st['p75'])}%{off}</div>{('<div style="font-size:11px;color:' + INK3 + ';margin-top:4px">' + html.escape(testo_soglia(st.get("soglia"))) + '</div>') if testo_soglia(st.get("soglia")) else ""}{riga_curva_email(st)}</div>"""


def riga_curva_email(st):
    if not MOSTRA_CURVA:
        return ""
    cv = (st or {}).get("curva") or {}
    if not cv.get("d"):
        return ""
    ea = cv.get("ea")
    t = _frase_curva(cv.get("si") if ea != "no" else cv.get("no"))
    if ea not in ("si", "no") and t:
        t = t.replace("Con l'esclusione automatica,", "Se c'è l'esclusione automatica,", 1)
    if not t:
        return ""
    return (f'<div style="font-size:12px;color:{INK};margin-top:8px">{html.escape(t)} '
            f'<b>Nella scheda calcoli il tuo ribasso consigliato in base al tuo limite.</b></div>')


def riga_gemelle(st):
    gm = st["gemelle"]
    pr = {"aperta": "gare aperte", "negoziata": "negoziate", "ristretta": "ristrette"}.get(gm.get("proc"), "gare")
    aff = {"alta": "affidabilità alta", "media": "affidabilità media",
           "bassa": "affidabilità bassa: conta l'offerta tecnica" if gm.get("crit") == "oepv" else
                    "affidabilità bassa: conta quante imprese offrono" if gm.get("crit") else "affidabilità bassa: criterio non indicato"}[gm["affidabilita"]]
    return html.escape(f"{st['n']} {pr} gemelle ({gm['zona']}) · {aff}")


def barra_ribasso(r):
    w = max(8, min(100, round(r / 30 * 100)))
    return f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:14px"><tr>
<td style="font-size:12px;color:{INK2};padding-bottom:6px">Ribasso di chi ha vinto, di solito</td>
<td align="right" style="font-size:13px;font-weight:700;color:{INK};padding-bottom:6px">{str(r).replace('.', ',')}%</td></tr>
<tr><td colspan="2"><div style="height:8px;background:#ececf0;border-radius:99px"><div style="height:8px;width:{w}%;background:{BLU};border-radius:99px"></div></div></td></tr></table>"""


# Gmail taglia le email oltre 102 KB: quando serve, i dettagli che stanno già nella scheda si accorciano (email_html sceglie il livello)
TETTO_EMAIL = 99_000
CORTA = {"livello": 0, "mini": 0, "n": 0}
COMPATTA = True      # schede corte nell'email (30/12/2026); False rimette quelle lunghe
PUNTI_CHIAVE = ("Requisiti", "Subappalto", "Sopralluogo", "Offerta")


def _quante(n):
    return n if CORTA["livello"] < 3 else max(4, n // 2)


def scheda(a, it, soa, tipo):
    CORTA["n"] += 1
    mini = CORTA["mini"] != 0 and CORTA["n"] > max(CORTA["mini"], 0)      # dalla gara n in poi solo l'essenziale; -1 = tutte
    cats = " · ".join(completa_categorie(it)["cat"] or []) or "categoria n.d."
    if tipo == "indagine":
        badge = pill("✉︎ Candidati per essere invitato", BLU, "#e8f1ff")
        accento = BLU
    else:
        rq_ = requisiti_gara(it)
        D = dati_verdetto(a, it, rq_, categorie_partecipa(it, rq_)[0])
        cl_ = {k.replace(" ", ""): v for k, v in (PER_ISCRITTO_EXTRA.get("classi") or {}).items()}
        S = {c.replace(" ", ""): cl_.get(c.replace(" ", "")) for c in soa or []}
        if D["cats"] and S and "ALTRA" not in soa:
            col, tit, deboli = verdetto(D, S, date.today().isoformat())
            manca = [c for c in it["cat"] if c.replace(" ", "") in {x["c"] for x in deboli} or (c.replace(" ", "") not in S)]
        else:                                            # senza categorie lette o senza SOA non si promette niente
            col, tit, manca = "n", "Controlla i requisiti nella scheda", []
        tinta, sfondo, accento = {"g": ("#1f9d55", "#e7f6ee", "#34c759"), "y": ("#b45309", "#fff6e5", "#ff9f0a"), "r": ("#c2410c", "#fdecea", "#ff3b30"), "n": (INK2, "#f0f0f3", "#c7c7cc")}[col]
        badge = pill(("● " if col != "n" else "") + tit + (f" ({', '.join(c.replace(' ', '') for c in manca[:3])})" if col == "y" and manca else ""), tinta, sfondo)
        if col in "yr" and manca and not COMPATTA:
            nomi = []
            for c in manca[:2]:
                ps, _ = partner_per(a, c, 3)
                if ps:
                    nomi.append(f"<b>{c.replace(' ', '')}</b>: " + ", ".join(html.escape(titolo_ente(p['nome'])) for p in ps))
            if nomi:
                badge += (f'<div style="font-size:12px;color:{INK2};margin-top:8px;line-height:1.5">🤝 Partner possibili in zona · '
                          + " · ".join(nomi) + f' <a href="{html.escape(url_scheda(it))}#partner" style="color:{BLU};text-decoration:none;font-weight:600">tutti ›</a></div>')
    badge += badge_arrivo(it)
    rib = ""
    ac = analisi_computo(it)
    if ac and ac.get("affidabile") is False:
        badge += (f'<div style="font-size:12px;color:#c2410c;margin-top:8px">📊 Computo: lettura da verificare, i totali non tornano con '
                  f'l\'importo della gara. Aprilo dai documenti.</div>')
        ac = None
    if ac:
        pz = ac["prezzari"][0] if ac["prezzari"] else None
        bits = [f"{ac['top3_quota']}% dell'importo in 3 lavorazioni"] if not ac.get("solo_sicurezza") else ["solo il computo della sicurezza è leggibile"]
        if ac["np_quota"] >= 15:
            bits.append(f"{ac['np_quota']}% in nuovi prezzi")
        if pz and pz["anno"] < 2026:
            bits.append(f"prezzario {pz['regione']} {pz['anno']}: prezzi vecchi")
        if ac.get("confronto") and abs(ac["confronto"]["diff"]) >= 2:
            d_ = ac["confronto"]["diff"]
            bits.append(f"prezzi {virgola(abs(d_))}% {'sotto' if d_ < 0 else 'sopra'} il prezzario 2026")
        rib_comp = (f'<div style="font-size:12px;color:{INK2};margin-top:10px">📊 <b>Computo</b> · ' + " · ".join(html.escape(b) for b in bits) +
                    f' <a href="{html.escape(url_scheda(it))}#computo" style="color:{BLU};text-decoration:none;font-weight:600">analisi ›</a></div>')
        coe = coerenza_gara(it, ac)
        if coe and coe["chiarire"]:
            n_ = len(coe["chiarire"])
            rib_comp += (f'<div style="font-size:12px;color:#c2410c;margin-top:6px">⚠️ <b>{n_} {"punto" if n_ == 1 else "punti"} da chiarire prima dell\'offerta</b> · '
                         f'{html.escape(coe["chiarire"][0]["titolo"].lower())}{" e altro" if n_ > 1 else ""} '
                         f'<a href="{html.escape(url_scheda(it))}#chiarire" style="color:{BLU};text-decoration:none;font-weight:600">domande pronte ›</a></div>')
        elif coe and len(coe["ok"]) >= 3:
            rib_comp += (f'<div style="font-size:12px;color:#1f9d55;margin-top:6px">✓ Computo coerente con bando, quadro economico ed elenco prezzi '
                         f'<a href="{html.escape(url_scheda(it))}#chiarire" style="color:{BLU};text-decoration:none;font-weight:600">dettagli ›</a></div>')
    else:
        rib_comp = ""
        coe = coerenza_gara(it, None)
        if coe and coe["chiarire"]:
            n_ = len(coe["chiarire"])
            rib_comp = (f'<div style="font-size:12px;color:#c2410c;margin-top:10px">⚠️ <b>{n_} {"punto" if n_ == 1 else "punti"} da chiarire prima dell\'offerta</b> · '
                        f'{html.escape(coe["chiarire"][0]["titolo"].lower())}{" e altro" if n_ > 1 else ""} '
                        f'<a href="{html.escape(url_scheda(it))}#chiarire" style="color:{BLU};text-decoration:none;font-weight:600">domande pronte ›</a></div>')
    if tipo == "bando":
        st = storico(a, it)
        # stesso disegno e stessi numeri della scheda (23/12/2026). Senza gare simili non si scrive un numero generico
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import pag_ribasso as _PR
        contesa = any(re.search(r"manodopera", x.get("titolo") or "", re.I) and re.search(r"ribass|scorpor", (x.get("titolo") or "") + (x.get("dettaglio") or ""), re.I)
                      for x in (coe or {}).get("chiarire") or [])
        rib = _PR.email(st, requisiti_gara(it), resta(st, ac), criterio(it), contesa,
                        {"pulito": pulito, "pubblico": pubblico, "euro": euro, "ente": titolo_ente}, url_scheda(it))
    res, avviso_doc = resoconto_certo(it)
    ufficiale = pulito(a["titolo"] or it["descr"] or "Lavori")
    if len(ufficiale) < 20 and (it.get("descr") or "").strip():   # titoli tipo "Lotto 1": meglio la descrizione
        ufficiale = pulito(it["descr"])
    descr = pulito(it.get("descr") or "")
    if descr and descr.lower() not in ufficiale.lower() and ufficiale.lower() not in descr.lower():
        ufficiale = f"{ufficiale} — {descr}"
    breve_tit = (res or {}).get("titolo")
    t = breve_tit or ufficiale
    titolo = html.escape(t if len(t) <= 120 else t[:115].rsplit(" ", 1)[0] + "…")
    oggetto = ""
    cosa = (f'<div style="font-size:13px;color:#c2410c;line-height:1.5;margin:0 0 10px">⏳ {html.escape(avviso_doc)}</div>'
            if avviso_doc else "")
    if res and res.get("lavori"):
        cosa = (f'<div style="font-size:14px;color:{INK};line-height:1.5;margin:0 0 10px">'
                f'<b style="color:{BLU}">Cosa si fa ·</b> {html.escape(res["lavori"])}</div>')
    if res and riga_non_pubblicati(it):
        cosa += (f'<div style="font-size:13px;color:#b45309;line-height:1.5;margin:0 0 10px">'
                 f'<b>📄 Cosa manca ·</b> {html.escape(riga_non_pubblicati(it))}</div>')
    lav = lavorazioni(res, ac)
    if lav:
        cosa += (f'<div style="font-size:13px;color:{INK2};line-height:1.55;margin:0 0 10px">'
                 f'<b style="color:{BLU}">Lavorazioni principali ·</b> {riga_lavorazioni(lav)}'
                 + ('' if (res or {}).get("lavorazioni") else f' <span style="color:{INK2}">(% sull\'importo, dal computo)</span>') + '</div>')
    oggetto = (f'<div style="margin:0 0 12px"><a href="{html.escape(url_scheda(it))}" style="font-size:14px;font-weight:600;color:{BLU};text-decoration:none">'
               f'▸ Leggi la descrizione completa</a></div>')
    link = html.escape(a.get("link") or SITE)
    breve = ""
    if res and res.get("punti"):
        righe = "".join(
            f'<tr><td valign="top" style="font-size:13px;color:{INK2};padding:5px 10px 5px 0;white-space:nowrap">{html.escape(p.get("t", ""))}</td>'
            f'<td style="font-size:13px;color:{INK};padding:5px 0">{html.escape(p.get("v", ""))}'
            f'{(" <span style=\"color:" + INK3 + ";font-size:11px\">· " + html.escape(p["fonte"]) + "</span>") if p.get("fonte") and CORTA["livello"] < 1 else ""}</td></tr>'
            for p in res["punti"][:9] if CORTA["livello"] < 2 or p.get("t") in PUNTI_CHIAVE)
        att = "".join(f'<div style="font-size:13px;color:#c2410c;margin-top:6px">⚠︎ {html.escape(x)}</div>' for x in (res.get("attenzione") or [])[:3])
        breve = (f'<div style="margin-top:16px;background:#f5f5f7;border-radius:16px;padding:14px 16px">'
                 f'<div style="font-size:12px;font-weight:700;color:{BLU};margin-bottom:6px">IN BREVE · letto dai documenti di gara</div>'
                 f'<table role="presentation" cellpadding="0" cellspacing="0" width="100%">{righe}</table>{att}'
                 + (f'<div style="font-size:12px;margin-top:8px"><a href="{html.escape(url_scheda(it))}" style="color:{BLU};font-weight:600;text-decoration:none">Tutti i punti con l\'articolo del disciplinare ›</a></div>' if CORTA["livello"] else "") + '</div>')
    if mini:
        rib = rib_comp = breve = ""
        cosa = f'<div style="font-size:14px;color:{INK};line-height:1.5;margin:0 0 10px">{html.escape(_breve(res["lavori"]))}</div>' if res and res.get("lavori") else ""
    if COMPATTA:
        # 30/12/2026 (Pierfranco: "troppo lunga e troppe informazioni"): nell'email resta quello che serve per decidere se aprire la gara.
        # Tutto il resto (in breve, ribassi, computo, partner, domande all'ente) è nella scheda sul sito, a un tocco.
        us = html.escape(url_scheda(it))
        cosa = (f'<div style="font-size:14px;color:{INK2};line-height:1.5;margin:0 0 14px">{html.escape(_breve(res["lavori"], 170))}</div>' if res and res.get("lavori") else
                f'<div style="font-size:13px;color:#b45309;line-height:1.5;margin:0 0 14px">⏳ {html.escape(_breve(avviso_doc, 150))}</div>' if avviso_doc else "")
        note = []
        if tipo == "bando" and not mini:
            import pag_ribasso as _PR2
            r1 = _PR2.riga(storico(a, it))
            if r1:
                note.append(f'<a href="{us}#ribasso" style="color:{INK2};text-decoration:none">{r1} <span style="color:{BLU};font-weight:600">›</span></a>')
        n_ch = len((coe or {}).get("chiarire") or [])
        if n_ch and not mini:
            note.append(f'<a href="{us}#chiarire" style="color:#c2410c;text-decoration:none">{n_ch} {"punto" if n_ch == 1 else "punti"} da chiarire prima dell\'offerta <span style="font-weight:600">›</span></a>')
        com = it.get("istat") and str(it["istat"]).title()
        if com and com.lower() in (a.get("ente") or "").lower():
            com = None
        luogo = " · ".join(x for x in [com, regione(it)] if x)
        return f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 12px;background:#ffffff;border-radius:22px;border:1px solid #ececf0">
<tr><td style="padding:20px 22px;border-left:4px solid {accento};border-radius:22px">
<div style="font-size:12px;color:{INK3};margin-bottom:6px">{html.escape((a['ente'] or '')[:70])}{(' · ' + html.escape(luogo)) if luogo else ''}{link_segui(a)}</div>
<div style="font-size:17px;font-weight:650;line-height:1.3;color:{INK};letter-spacing:-.01em;margin-bottom:8px"><a href="{us}" style="color:{INK};text-decoration:none">{titolo}</a></div>
{cosa}<table role="presentation" cellpadding="0" cellspacing="0"><tr>
<td style="font-size:24px;font-weight:700;letter-spacing:-.03em;color:{INK};padding-right:12px;white-space:nowrap">{euro(it.get('valore'))}</td>
<td style="font-size:12px;color:{INK2}">{html.escape(_breve(cats, 60))}</td></tr></table>
<div style="margin-top:12px">{badge} &nbsp;{scad_pill(scad_di(it, a), it.get('cig'))}{(' &nbsp;' + pill('Regione vicina · ' + html.escape(regione(it) or ''), INK2, '#f0f0f3')) if it.get('_zona') == 'vicina' else ''}</div>
{''.join(f'<div style="font-size:13px;line-height:1.4;margin-top:{12 if i == 0 else 6}px">{x}</div>' for i, x in enumerate(note))}
<table role="presentation" cellpadding="0" cellspacing="0" style="margin-top:16px"><tr>
<td style="background:{BLU};border-radius:999px"><a href="{us}" style="display:inline-block;padding:10px 18px;color:#ffffff;font-size:14px;font-weight:600;text-decoration:none">Apri la scheda</a></td>
<td style="padding-left:14px;font-size:13px"><a href="{link}" style="color:{INK2};text-decoration:none">Documenti ›</a></td></tr></table>
</td></tr></table>"""
    com = it.get("istat") and str(it["istat"]).title()
    if com and com.lower() in (a.get("ente") or "").lower():
        com = None
    luogo = " · ".join(x for x in [com, regione(it)] if x)
    return f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 14px;background:#ffffff;border-radius:22px;border:1px solid #ececf0">
<tr><td style="padding:20px 22px;border-left:4px solid {accento};border-radius:22px">
<div style="font-size:12px;color:{INK3};margin-bottom:6px">{html.escape((a['ente'] or '')[:70])}{(' · ' + html.escape(luogo)) if luogo else ''}{link_segui(a)}</div>
<div style="font-size:17px;font-weight:650;line-height:1.3;color:{INK};letter-spacing:-.01em;margin-bottom:12px">{titolo}</div>
{oggetto}{cosa}<table role="presentation" cellpadding="0" cellspacing="0"><tr>
<td style="font-size:26px;font-weight:700;letter-spacing:-.03em;color:{INK};padding-right:14px">{euro(it.get('valore'))}</td>
<td style="font-size:12px;color:{INK2}">{html.escape(cats)}</td></tr></table>
<div style="margin-top:12px">{badge} &nbsp;{scad_pill(scad_di(it, a), it.get('cig'))}{(' &nbsp;' + pill('Regione vicina · ' + html.escape(regione(it) or ''), INK2, '#f0f0f3')) if it.get('_zona') == 'vicina' else ''}</div>
{rib}
{rib_comp}
{breve}
<table role="presentation" cellpadding="0" cellspacing="0" style="margin-top:16px"><tr>
<td style="background:{BLU};border-radius:999px"><a href="{link}" style="display:inline-block;padding:10px 18px;color:#ffffff;font-size:14px;font-weight:600;text-decoration:none">Apri i documenti</a></td>
<td style="padding-left:12px;font-size:12px"><a href="{html.escape(url_anac(a) or SITE)}" style="color:{INK2};text-decoration:none">Avviso ANAC ›</a></td>
<td style="padding-left:12px;font-size:11px;color:{INK3}">CIG {html.escape(it.get('cig') or '')}</td></tr></table>
</td></tr></table>"""



_IMPORTO = r"(?:€|euro|eur\.?)?\s*([0-9]{1,3}(?:[.\s'´][0-9]{3})*(?:,[0-9]{1,2})|[0-9]{4,9}(?:,[0-9]{1,2})?)"


def _importi_vicini(testo, chiave, finestra=160):
    """Importi in euro scritti vicino a una parola chiave (es. 'costi della manodopera ... € 12.345,67')."""
    out = []
    for m in re.finditer(chiave, testo, re.I):
        pezzo = testo[m.end(): m.end() + finestra]
        for n in re.finditer(_IMPORTO, pezzo):
            v = n.group(1)
            prima = pezzo[max(0, n.start(1) - 2):n.start(1)]
            # numeri di legge e anni ("D.Lgs. 81/2008", "art. 100", "2023") non sono importi
            if "/" in prima or re.fullmatch(r"(?:19|20)\d\d", v) or re.search(r"(?:art|n|comma|c)\.?\s*$", pezzo[max(0, n.start(1) - 8):n.start(1)], re.I):
                continue
            v = re.sub(r"[.\s'´]", "", v).replace(",", ".")
            try:
                x = float(v)
            except ValueError:
                continue
            if x >= 100:
                out.append(x)
                break
    return out


def costo_lavoro(testi, totale, valore):
    """Costi della manodopera (non ribassabili, art. 41 c. 14 D.Lgs. 36/2023): prima dal bando/disciplinare,
    poi dal quadro d'incidenza della manodopera. Restituisce importo, quota sui lavori e fonte."""
    chiave = r"(?:costi?|importo|oneri|spesa)\s+(?:complessiv[oi]\s+)?(?:stimat[oi]\s+)?(?:della|per\s+la|di)\s+manodopera"
    ordine = sorted(testi, key=lambda x: 0 if x[1] in ("disciplinare", "bando", "lettera_invito", "avviso") else
                    (1 if re.search(r"manodopera", x[0], re.I) else 2))
    for nome, tipo, t in ordine:
        for x in _importi_vicini(t, chiave):
            if 0.03 * totale <= x <= 0.75 * max(totale, valore):
                return {"importo": round(x, 2), "quota": round(x / totale * 100, 1), "fonte": nome[:80]}
    # quadro d'incidenza: percentuale complessiva
    for nome, tipo, t in ordine:
        if not re.search(r"manodopera|incidenza", nome, re.I):
            continue
        for m in re.finditer(r"(?:totale|complessiv|incidenza\s+media)[^%\n]{0,90}?(\d{1,2}[,.]\d{1,3})\s*%", t, re.I):
            q = float(m.group(1).replace(",", "."))
            if 3 <= q <= 75:
                return {"importo": round(totale * q / 100, 2), "quota": round(q, 1), "fonte": nome[:80]}
    return None


def costi_sicurezza(testi, valore):
    """Costi/oneri della sicurezza non soggetti a ribasso, dal bando o dal disciplinare."""
    chiave = r"(?:costi|oneri)\s+(?:per\s+la|della|relativi\s+alla)\s+sicurezza"
    for nome, tipo, t in sorted(testi, key=lambda x: 0 if x[1] in ("disciplinare", "bando", "lettera_invito", "avviso") else 1):
        for x in _importi_vicini(t, chiave):
            if 0.002 * valore <= x <= 0.15 * valore:
                return {"importo": round(x, 2), "fonte": nome[:80]}
    return None


def controllo_quantita(testi, elenco):
    """Confronta le quantità delle voci principali del computo con quelle scritte nella relazione tecnica:
    segnala solo differenze evidenti (oltre il 30%), con la frase da cui viene il numero."""
    from computo import _tok, _um
    rel = " ".join(t for n, tipo, t in testi if tipo == "relazione" or re.search(r"relazione", n, re.I))
    if len(rel) < 500:
        return []
    frasi = re.split(r"(?<=[.;:])\s+", re.sub(r"\s+", " ", rel))
    unita = {"m2": r"m(?:q|2|²)|metri\s+quadr\w*", "m3": r"m(?:c|3|³)|metri\s+cub\w*", "m": r"m(?:l)?|metri(?:\s+lineari)?",
             "kg": r"kg", "cad": r"n\.?|nr\.?|pezzi|elementi"}
    out = []
    for r in sorted(elenco, key=lambda r: -r["imp"])[:8]:
        u = _um(r["um"])
        if u not in unita or not r.get("qta"):
            continue
        q = _tok(r["descr"])
        for fr in frasi:
            ft = _tok(fr)
            if len(q & ft) < 3:
                continue
            # solo quantità complessive ("per circa 540 mq", "superficie totale di 1.200 m2"), non misure di un pezzo ("barre lunghe 5 m")
            for m in re.finditer(r"(?:circa|complessiv\w*|totale\s+(?:di\s+)?|superficie\s+(?:di\s+)?|sviluppo\s+(?:di\s+)?|per\s+(?:un\s+totale\s+di\s+)?)\s*"
                                 r"(\d{1,3}(?:\.\d{3})*(?:,\d+)?|\d+(?:,\d+)?)\s*(?:" + unita[u] + r")\b", fr, re.I):
                try:
                    n = float(m.group(1).replace(".", "").replace(",", "."))
                except ValueError:
                    continue
                if n <= 0:
                    continue
                scarto = (r["qta"] - n) / n * 100
                if abs(scarto) > 30 and n >= 10:
                    out.append({"n": r["n"], "descr": r["descr"], "um": r["um"], "computo": r["qta"], "relazione": n,
                                "scarto": round(scarto), "frase": fr[:220]})
                break
            if out and out[-1]["n"] == r["n"]:
                break
    return out[:5]

def analisi_computo(it, giorno=None):
    """Analisi del computo metrico, se tra i documenti scaricati c'è (testi/AAAA/MM/GG/CIG/computo.json.gz)."""
    import glob
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from computo import analisi
    cig = it.get("cig")
    if not cig:
        return None
    for f in sorted(glob.glob(f"testi/*/*/*/{cig}/computo.json.gz"), reverse=True)[:1]:
        try:
            docs = json.load(gzip.open(f, "rt"))
        except Exception:
            return None
        migliore, testo_m = None, ""
        for solo_sic in (False, True):   # prima il computo dei lavori; se non è leggibile, quello della sicurezza (dichiarato tale)
            for d in docs:
                if d.get("tipo") == "computo" or re.search(r"comput|metrico", d.get("nome", ""), re.I):
                    e_sic = bool(re.search(r"sicurezza|oneri|PSC|manodopera", d.get("nome", "").split("/")[-1], re.I)
                                 or re.search(r"(computo|stima)[^\n]{0,60}(oneri|costi)[^\n]{0,30}sicurezza", (d.get("testo") or "")[:1500], re.I))
                    if e_sic != solo_sic:
                        continue
                    a = analisi(d.get("testo") or "")
                    if a and (not migliore or a["voci"] > migliore["voci"]):
                        migliore, testo_m = a, d.get("testo") or ""
                        migliore["solo_sicurezza"] = solo_sic
            if migliore:
                break
        # computo diviso in più file (opere edili, impianti, strutture...): se il migliore da solo è lontano dall'importo
        # della gara, provo a unire i computi dei lavori diversi tra loro (i doppioni "aggiornati" con lo stesso totale li scarto)
        base = it.get("valore") or 0
        if migliore and not migliore.get("solo_sicurezza") and base and not (0.5 <= migliore["totale"] / base <= 1.6):
            pezzi, totali = [], []
            for d in docs:
                nm = d.get("nome", "").split("/")[-1]
                if not (d.get("tipo") == "computo" or re.search(r"comput|metrico", nm, re.I)):
                    continue
                if re.search(r"sicurezza|oneri|PSC|manodopera", nm, re.I):
                    continue
                a = analisi(d.get("testo") or "")
                if not a or any(abs(a["totale"] - t) <= 0.01 * t for t in totali):
                    continue
                totali.append(a["totale"])
                pezzi.append(d.get("testo") or "")
            if len(pezzi) > 1:
                unito = analisi("\n".join(pezzi))
                if unito and 0.5 <= unito["totale"] / base <= 1.6:
                    unito["solo_sicurezza"], unito["unito"] = False, len(pezzi)
                    migliore, testo_m = unito, "\n".join(pezzi)
        if migliore:
            try:
                altri = json.load(gzip.open(f.replace("computo.json.gz", "testi.json.gz"), "rt"))
            except Exception:
                altri = []
            testi = [(d.get("nome", ""), d.get("tipo", ""), d.get("testo") or "") for d in docs + altri]
            valore = it.get("valore") or migliore["totale"]
            migliore["manodopera"] = costo_lavoro(testi, migliore["totale"], valore)
            migliore["sicurezza"] = costi_sicurezza(testi, valore)
            migliore["quantita"] = controllo_quantita(testi, (migliore.get("aggiornato") or {}).get("elenco") or [])
            from computo import voci as _voci
            migliore["_voci"], migliore["_testi"] = _voci(testo_m), testi     # per il controllo computo/progetto
            # VERIFICA PUNTUALE del totale letto: un computo dei lavori deve valere quanto i lavori della gara.
            # Se il totale delle voci lette è molto lontano dall'importo a base di gara, la lettura è parziale o sbagliata:
            # in quel caso la scheda non mostra cifre come se fossero vere.
            base = it.get("valore") or 0
            tot = migliore.get("totale") or 0
            migliore["affidabile"], migliore["motivo_lettura"] = True, ""
            from computo import totali_dichiarati as _td
            _dich = _td(testo_m)
            _somma = sum(v["imp"] for v in migliore["_voci"])
            if not migliore.get("solo_sicurezza"):
                if tot < 1000:
                    migliore["affidabile"], migliore["motivo_lettura"] = False, f"il totale letto ({euro(tot)}) è troppo basso per un computo dei lavori"
                elif not migliore.get("unito") and _dich and not any(abs(_somma - d) <= max(1, 0.001 * d) for d in _dich) \
                        and not (base and abs(_somma - base) <= max(1, 0.001 * base)):      # lavori + sicurezza = importo di gara: torna
                    # CONTROLLO AL CENTESIMO: il computo scrive il suo totale; se le voci lette non lo rifanno, non mostro cifre
                    migliore["affidabile"] = False
                    migliore["motivo_lettura"] = (f"le voci lette sommano {euro(_somma)}, ma il computo riporta un totale di "
                                                  f"{euro(max(_dich))}: lettura incompleta, da verificare sul documento")
                elif base and not (0.5 <= tot / base <= 1.6):
                    migliore["affidabile"] = False
                    migliore["motivo_lettura"] = (f"le voci lette sommano {euro(tot)}, contro {euro(base)} di lavori a base di gara: "
                                                  f"il computo è diviso in più file o non si legge tutto")
        return migliore
    return None


_COERENZA = {}


def coerenza_documenti(cig):
    """Senza un computo leggibile: le differenze tra i documenti trovate leggendoli (disciplinare, capitolato, relazioni).
    Come sempre, resta solo ciò che ha ogni frase citata ritrovata parola per parola nel documento."""
    import glob
    k = (cig, "documenti")
    if k not in _COERENZA:
        from coerenza import verifica_fase2
        _COERENZA[k] = None
        f2 = _fase2(cig)
        ff = sorted(glob.glob(f"testi/*/*/*/{cig}/testi.json.gz"), reverse=True)[:1] if f2 else []
        try:
            testi = [(d.get("nome") or "", d.get("tipo"), d.get("testo") or "") for f in ff for d in json.load(gzip.open(f, "rt"))]
            v = verifica_fase2(f2, testi) if testi else None
            if v and v["chiarire"]:
                _COERENZA[k] = {"ok": [], "chiarire": [dict(x, fase=2) for x in v["chiarire"]], "info": [], "fase2": True, "solo_documenti": True}
        except Exception as ex:
            print("coerenza documenti", cig, ex)
    return _COERENZA[k]


def coerenza_gara(it, ac, rq=None):
    """Controllo computo/progetto (pipeline/coerenza.py), una volta per gara."""
    cig = it.get("cig")
    if not ac or not ac.get("_voci") or ac.get("solo_sicurezza") or ac.get("affidabile") is False:
        return coerenza_documenti(cig)
    if cig not in _COERENZA:
        from coerenza import controlla, verifica_fase2
        try:
            r = controlla(it, rq if rq is not None else requisiti_gara(it), ac, ac["_voci"], ac.get("_testi") or [])
            f2 = verifica_fase2(_fase2(cig), ac.get("_testi") or [])
            if r is not None and f2:
                r["ok"] += [x["testo"] for x in f2["ok"]]
                r["chiarire"] += [dict(x, fase=2) for x in f2["chiarire"]]
                r["fase2"] = True
            _COERENZA[cig] = r
        except Exception as ex:
            print("coerenza", cig, ex)
            _COERENZA[cig] = None
    return _COERENZA[cig]


_F2 = None


def _fase2(cig):
    """Risultati della lettura di Claude (coerenza2/AAAA/MM/GG.json), se ci sono."""
    global _F2
    if _F2 is None:
        import glob
        _F2 = {}
        for f in sorted(glob.glob("coerenza2/*/*/*.json")):
            try:
                _F2.update(json.load(open(f)))
            except Exception:
                pass
    return _F2.get(cig)


_SICUREZZA = re.compile(r"sicurezza|apprestament|\bPSC\b|oneri", re.I)
_PREFISSO = re.compile(r"^\s*(?:-\s*)?(?:(?:la\s+)?fornitura|f\.\s*e\s*p\.?|posa|realizzazione|esecuzione|installazione|messa)"
                       r"(?:\s+(?:ed?|in opera|ed installazione|e posa|e messa|e installazione|in opera ed?|su\s+\w+(?:\s+\w+)?)){0,4}\s+(?:di|del|della|dei|delle|degli|d')?\s*-?\s*", re.I)


def nome_voce(d):
    """Nome breve di una voce di computo: 'Fornitura e posa in opera di INFISSO IN PVC...' -> 'Infisso in PVC...'."""
    # prezzario Lombardia 2026: "OPERA: Sistema finestra, a battente di lega..." → l'etichetta non è il nome della lavorazione
    d = re.sub(r"^\s*(?:OPERA|LAVORAZIONE|PRODOTTO|RISORSA)\s*:\s*", "", d or "")
    t = re.sub(r"\s+", " ", d or "").strip()
    dove = re.search(r"\bsu\s+(?:parete|pareti|superfici\w*|copertur\w*|solai\w*|muratur\w*)(?:\s+\w+)?", t[:80], re.I)
    for _ in range(2):
        t = _PREFISSO.sub("", t, count=1)
    luogo = re.match(r"^(su|in|a)\s+(\w+)", t, re.I)
    if luogo:   # "su scarpate, pareti rocciose ..., di funi di acciaio" -> "funi di acciaio ... su scarpate"
        ogg = re.search(r"[,)]\s*(?:di|dei|delle|degli|del|della)\s+(?!qualsiasi|personale|grado)([a-zà-ü].{8,})", t[:260], re.I)
        if ogg:
            t = ogg.group(1)
            dove = re.match(r"(?:su|in|a)\s+\w+", luogo.group(0), re.I)
    t = re.sub(r"\s[a-h]\s?-(?=\S).*$", "", t[:300])   # "Per opere in elevazione b -padiglione C/5" -> "Per opere in elevazione"
    t = re.split(r"\s[-–]\s|\.\s|;|:|\s\(|,|\s(?:da eseguir\w*|eseguit\w*|realizzat\w*|costituit\w*|parzialmente|in possesso|compres\w*|di qualsiasi|mediante|con\s)", t)[0].strip(" ,.-")
    if len(t.split()) < 2 and dove:
        t += " " + dove.group(0)
    t = re.sub(r"^([A-ZÀ-Ü]{4,})\b", lambda m: m.group(1).capitalize(), t)
    if t.isupper() or sum(c.isupper() for c in t[:30]) > 12:
        t = t.lower()
    t = re.sub(r"\b[A-ZÀ-Ü]{2,}\b", lambda m: m.group(0) if m.group(0) in ("PVC", "CE", "HDPE", "LED", "UPS", "ETICS", "DN", "PE", "PP", "PEAD", "CLS", "XPS", "EPS") else m.group(0).lower(), t)
    t = re.sub(r"(?<=\s)(kw|pvc|ce|etics|ca|c\.a\.|hdpe|led|ups)\b", lambda m: m.group(1).upper(), t, flags=re.I)
    if len(t) > 60:
        t = t[:58].rsplit(" ", 1)[0] + "…"
    return t[:1].upper() + t[1:]


def lavorazioni(res, ac, n=5):
    """Le lavorazioni principali con il loro peso sull'importo: dal resoconto (raggruppate per tipo) o, in mancanza, dal computo."""
    out = []
    for x in (res or {}).get("lavorazioni") or []:
        if isinstance(x, dict) and x.get("cosa"):
            out.append((x["cosa"], x.get("quota")))
    if out:
        return out[:n]
    if ac and ac.get("top"):
        for v in ac["top"]:
            if _SICUREZZA.search(v["descr"][:200]):
                continue
            nome = nome_voce(v["descr"])
            if nome and all(nome.lower() != o[0].lower() for o in out):
                out.append((nome, v["quota"]))
        return out[:min(n, 4)]
    return []


def riga_lavorazioni(lav, email=True):
    if not lav:
        return ""
    pezzi = [f"{html.escape(c)}" + (f' <b>{round(q)}%</b>' if q else "") for c, q in lav]
    return " · ".join(pezzi)


def url_anac(a):
    """Avviso ufficiale sulla Piattaforma di pubblicità legale ANAC: funziona sempre, anche quando il link dell'ente no."""
    return f"https://pubblicitalegale.anticorruzione.it/bandi/{a['id']}" if a.get("id") else None


_RAPPORTI = {}


def esito_documenti(it):
    """Come è andato lo scarico dei documenti per questa gara (da testi/AAAA/MM/GG/rapporto.json)."""
    import glob
    if not _RAPPORTI:
        for f in glob.glob("testi/*/*/*/rapporto.json"):
            try:
                for r in json.load(open(f)):
                    _RAPPORTI[r["cig"]] = r
            except Exception:
                pass
        _RAPPORTI["_"] = {}
    return (_RAPPORTI.get(it.get("cig") or "") or {}).get("esito", "")


_TIPI_DOC = {}


CHIUSA = re.compile(r"annullat|revocat|conclus|aggiudicat|desert|sospes|chius|scadut", re.I)


def stato_portale(it):
    """Stato della gara come lo scrive ADESSO il portale ("In corso", "Conclusa - Annullata/revocata ...")."""
    esito_documenti(it)
    return (_RAPPORTI.get(it.get("cig") or "") or {}).get("stato_portale")


def chiusa_sul_portale(it):
    s = stato_portale(it) or ""
    return bool(s and CHIUSA.search(s) and not re.search(r"in corso|aperta|in pubblicazione", s, re.I))


def _scadenza_traspare(cig, r):
    """Traspare: la scadenza sta nella pagina della gara salvata con i documenti ("Data di scadenza ricezione offerte: 04/01/2027 12:00"),
    e comprende le proroghe che ANAC non sempre riceve (Ater Pescara, 24/12/2026: ANAC 28/12, portale e disciplinare 04/01)."""
    import glob
    r["_traspare"] = True
    for f in glob.glob(f"testi/*/*/*/{cig}/testi.json.gz"):
        try:
            for d in json.load(gzip.open(f, "rt")):
                m = "PAGINA DELLA GARA" in (d.get("nome") or "") and re.search(
                    r"scadenza ricezione offerte\s*:?\s*(\d\d)/(\d\d)/(20\d\d)\s+(\d\d):(\d\d)", d.get("testo") or "", re.I)
                if m:
                    from zoneinfo import ZoneInfo
                    r["scadenza_portale"] = datetime(int(m[3]), int(m[2]), int(m[1]), int(m[4]), int(m[5]), tzinfo=ZoneInfo("Europe/Rome")).isoformat()
        except Exception as ex:
            print("  pagina Traspare non letta", cig, ex)


def scad_di(it, a):
    """Scadenza dell'offerta: quella letta ORA sul portale della gara (tiene conto delle rettifiche/proroghe),
    altrimenti quella dei dati ANAC."""
    esito_documenti(it)
    r = _RAPPORTI.get(it.get("cig") or "") or {}
    if "traspare.com" in (r.get("url") or "") and not r.get("scadenza_portale") and not r.get("_traspare"):
        _scadenza_traspare(it["cig"], r)
    lotto, avviso = it.get("scadenza"), (a or {}).get("scadenza")
    # sul singolo lotto ANAC scrive solo il giorno ("2027-02-08+01:00"): letto come orario diventava "ore 01:00".
    # L'ora vera sta sull'avviso: si usa quella se il giorno è lo stesso, altrimenti il giorno senza ora.
    if lotto and re.fullmatch(r"\d{4}-\d\d-\d\d(?:Z|[+-]\d\d:\d\d)?", lotto):
        d_avviso = giorni_a(avviso)[0] if avviso else None
        lotto = avviso if d_avviso and d_avviso.strftime("%Y-%m-%d") == lotto[:10] else lotto[:10]
    if not r.get("scadenza_portale") and isinstance(lotto or avviso, str) and "T" in (lotto or avviso):
        return ora_italiana(a, it, lotto or avviso)
    s = r.get("scadenza_portale") or lotto or avviso
    # mezzanotte UTC esatta = l'ente ha scritto solo il giorno: niente "ore 01:00" (o 02:00 d'estate)
    return s[:10] if isinstance(s, str) and re.search(r"T00:00:00(?:\.0+)?(?:Z|\+00:00)$", s) else s


MESI_N = {m: i + 1 for i, m in enumerate("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split())}


def data_ora(t):
    """Prima data (con l'ora vicina, se c'è) di una frase: 'Entro le ore 12:00 dell'8 febbraio 2027'."""
    m = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](20\d\d)\b", t)
    if m:
        g, me, a = int(m[1]), int(m[2]), int(m[3])
    else:
        m = re.search(r"\b(\d{1,2})°?\s+(" + "|".join(MESI_N) + r")\s+(20\d\d)", t, re.I)
        if not m:
            return None, None
        g, me, a = int(m[1]), MESI_N[m[2].lower()], int(m[3])
    try:
        d = date(a, me, g)
    except ValueError:
        return None, None
    zona = t[max(0, m.start() - 45):m.end() + 40]
    altra = re.search(r"\d{1,2}[/.]\d{1,2}(?:[/.]20\d\d)?", t[m.end():m.end() + 40])       # l'ora della seduta non è quella della scadenza
    if altra:
        zona = t[max(0, m.start() - 45):m.end() + altra.start()]
    o = re.search(r"(?:ore|h\.?)\s*(\d{1,2})(?:[:.,](\d{2}))?", zona, re.I)
    return d, (int(o[1]), int(o[2] or 0)) if o and int(o[1]) < 24 else None


# Alcuni portali mandano ad ANAC l'ora italiana con l'etichetta di Greenwich ("12:00Z" = mezzogiorno in Italia): convertita diventava
# "ore 13:00" o "00:59" del giorno dopo. Verificato il 23/12/2026 confrontando ANAC e disciplinari, e con la distribuzione delle ore per portale.
ORA_GIA_ITALIANA = re.compile(r"start\.toscana\.it|webs\.rete\.toscana\.it|acquistinretepa\.it|sintel\.regione\.lombardia|ariaspa\.it", re.I)


def ora_italiana(a, it, s):
    """Scadenza con l'ora giusta: 1) quella letta nei documenti, 2) la regola del portale, 3) nel dubbio solo il giorno."""
    m = re.match(r"(\d{4}-\d\d-\d\d)T(\d\d):(\d\d)", s)
    utc = re.search(r"(?:Z|\+00:00)$", s)
    if not m or not utc:
        return s
    if (m[2], m[3]) == ("00", "00"):
        return m[1]                                   # l'ente ha scritto solo il giorno
    conv, _ = giorni_a(s)
    scritta = datetime.fromisoformat(f"{m[1]}T{m[2]}:{m[3]}:00")
    punti = {p.get("t"): p.get("v") or "" for p in (RESOCONTI.get(it.get("cig") or "") or {}).get("punti") or []}
    d, o = data_ora(punti.get("Offerta") or punti.get("Scadenza") or "")
    if d and o:
        letta = datetime(d.year, d.month, d.day, *o)
        if letta == scritta or (conv and abs((conv.replace(tzinfo=None) - letta).total_seconds()) <= 3600):
            return letta.strftime("%Y-%m-%dT%H:%M:%S")
    if (m[2] == "23" and m[3] >= "30") or (m[2] == "00" and m[3] <= "05"):
        return scritta.strftime("%Y-%m-%dT%H:%M:%S")          # 23:59 è una scadenza vera, 00:59 no
    if str(it.get("scadenza") or "").endswith("Z") and "acquistitelematici" not in str((a or {}).get("link") or "") and m[2] not in ("21", "22"):
        return scritta.strftime("%Y-%m-%dT%H:%M:%S") if ORA_GIA_ITALIANA.search(str((a or {}).get("link") or "")) else m[1]
    return s


def documenti_completi(it):
    """CONTROLLO CERTOSINO prima di dire qualcosa al cliente: la gara è "letta tutta" solo se
    1) lo scaricamento è riuscito, 2) tutti i documenti elencati sulla pagina della gara sono stati scaricati,
    3) tra i documenti ci sono quelli che regolano la gara (bando, disciplinare, lettera d'invito o avviso).
    Restituisce (True, "") oppure (False, spiegazione per il cliente)."""
    import glob
    cig = it.get("cig") or ""
    esito_documenti(it)
    r = _RAPPORTI.get(cig) or {}
    sd = (_controllo_certosino().get(cig) or {}).get("senza_documenti")
    if sd and not (r and r.get("esito") == "ok"):
        return False, "📄 Cosa manca: " + sd
    if not r or r.get("esito") != "ok":
        return False, ""
    if cig not in _TIPI_DOC:
        tipi, cita_progetto = set(), False
        for f in sorted(glob.glob(f"testi/*/*/*/{cig}/testi.json.gz"), reverse=True)[:1]:
            try:
                dd = json.load(gzip.open(f, "rt"))
                tipi = {d.get("tipo") for d in dd}
                regole = " ".join((d.get("testo") or "")[:200000] for d in dd if d.get("tipo") in ("disciplinare", "bando", "lettera_invito"))
                cita_progetto = bool(re.search(r"progetto\s+(esecutivo|definitivo)\s+e\s+(relativi\s+)?(allegati|elaborati)|"
                                               r"elaborati\s+(progettuali|del\s+progetto)", regole, re.I))
            except Exception:
                pass
        _TIPI_DOC[cig] = tipi | ({"_cita_progetto"} if cita_progetto else set())
    mancano = 0 if (_controllo_certosino().get(cig) or {}).get("certa") else r.get("mancanti") or 0      # il certosino sa quali mancano e perché
    if mancano:
        return False, (f"Documenti in verifica: la pagina della gara ne elenca {r.get('elencati')}, ne abbiamo letti "
                       f"{r.get('scaricati')}. Il riassunto compare solo quando li abbiamo letti tutti.")
    if not (_TIPI_DOC[cig] & {"disciplinare", "bando", "lettera_invito", "avviso"}):
        return False, ("Documenti in verifica: tra quelli scaricati non ci sono ancora bando o disciplinare. "
                       "Il riassunto compare solo quando li abbiamo letti.")
    if ("_cita_progetto" in _TIPI_DOC[cig] and not (_TIPI_DOC[cig] & {"computo", "capitolato", "relazione", "progetto", "elenco_prezzi"})
            and cig not in _controllo_certosino()):     # con il controllo certosino il progetto non pubblicato si dice nella scheda
        return False, ("Documenti in verifica: il disciplinare elenca il progetto esecutivo tra i documenti di gara, ma sul portale "
                       "non è pubblicato. Il riassunto compare solo quando abbiamo letto anche il progetto.")
    # controllo certosino complessivo (tools/controllo_certosino.py): documenti tutti letti e computo che torna al centesimo
    cc = _controllo_certosino().get(cig)
    if cc and not cc.get("certa") and cc.get("senza_documenti"):
        return False, "📄 Cosa manca: " + cc["senza_documenti"]
    if cc and not cc.get("certa"):
        return False, ("Documenti in verifica: " + "; ".join(cc.get("problemi") or [])[:400] +
                       ". Il riassunto compare solo quando tutto torna.")
    return True, ""


_CC = []


def _controllo_certosino():
    if not _CC:
        try:
            _CC.append(json.load(open("abbonati/controllo_certosino.json")))
        except Exception:
            _CC.append({})
    return _CC[0]


def non_pubblicati(it):
    """Documenti citati dalla gara ma non pubblicati dall'ente (tutto il resto letto per intero): la scheda lo dice."""
    cc = _controllo_certosino().get(it.get("cig") or "") or {}
    esito_documenti(it)
    a_mano = [f"verifica manuale: {u}" for u in ((_RAPPORTI.get(it.get("cig") or "") or {}).get("verifica_manuale") or [])[:2]]
    return ((cc.get("non_pubblicati") or []) if cc.get("certa") else []) + a_mano


def riga_non_pubblicati(it):
    m = non_pubblicati(it)
    if not m:
        return ""
    a_mano = [x.split(": ", 1)[1] for x in m if x.startswith("verifica manuale: ")]
    if a_mano:                       # pagina dell'ente con "non sono un robot": la apre l'impresa, noi non aggiriamo il blocco
        t = ("Altri documenti (di solito il progetto) sono su una pagina dell'ente che il nostro programma non può aprire (di solito chiede di confermare di non essere un robot): aprila tu da "
             + " e ".join(a_mano) + ". Il riassunto è fatto sui documenti pubblicati sul portale di gara, letti tutti.")
        m = [x for x in m if not x.startswith("verifica manuale: ")]
        return t + (" Non pubblicati dall'ente: " + "; ".join(m) + "." if m else "")
    chiusi = [x for x in m if "protetta" in x]
    if chiusi:                       # il documento c'è, ma lo apre l'impresa con la password scritta dall'ente
        m = [x for x in m if x not in chiusi]
        t = "Il progetto è in una cartella online protetta: link e password sono sulla pagina della gara (pulsante «Apri i documenti di gara»). Il riassunto è fatto sugli altri documenti, letti tutti."
        if not m:
            return t
        return t + " Non pubblicati dall'ente: " + "; ".join(m) + "."
    return ("Mancano tra i documenti pubblicati dall'ente: " + "; ".join(m) +
            ". Tutti gli altri documenti della gara sono stati letti per intero; chiedere il mancante alla stazione appaltante.")


_NOTA_INTERNA = re.compile(r"controll[oi] del programma|programma segnala|controlli automatici del programma", re.I)


def senza_note_interne(res):
    """All'impresa arrivano solo i fatti: via le frasi in cui chi ha scritto l'analisi parla dei nostri controlli interni."""
    if not res or not _NOTA_INTERNA.search(json.dumps(res, ensure_ascii=False)):
        return res
    def pulisci(t):
        if not isinstance(t, str) or not _NOTA_INTERNA.search(t):
            return t
        t = re.sub(r"\s*[;,]\s*controllo del programma\s*$", "", t)
        t = re.sub(r"\s+(?:secondo|come da) (?:il )?controllo del programma", "", t)
        return " ".join(f for f in re.split(r"(?<=[a-zàèéìòù0-9)%€][.;])\s+(?=[A-ZÈ«])", t) if not _NOTA_INTERNA.search(f)).strip()
    out = dict(res)
    out["lavori"] = pulisci(res.get("lavori") or "")
    out["punti"] = [q for q in ({**p, "v": pulisci(p.get("v")), "fonte": pulisci(p.get("fonte"))} for p in res.get("punti") or []) if q.get("v")]
    out["attenzione"] = [x for x in (pulisci(y) for y in res.get("attenzione") or []) if x]
    return out


def resoconto_certo(it):
    """Il resoconto si mostra solo se è stato scritto su TUTTI i documenti della gara."""
    res = senza_note_interne(RESOCONTI.get(it.get("cig") or "") or {})
    ok, avviso = documenti_completi(it)
    return (res if ok else {}), avviso


_REQ = {}


def _durata_del_lotto(out, docs, cig):
    """Gare a lotti con tempi diversi ("Lotto 1 - in 151 giorni; Lotto 2 - in 190 giorni"): vale il tempo del lotto di questo CIG,
    riconosciuto dall'analisi della gara. Se non si sa quale sia, la durata non si scrive: meglio niente che quella di un altro lotto."""
    du = out.get("durata")
    if not du or du.get("quadro"):
        return out
    lotti = {}
    for d in docs:
        for n, g in re.findall(r"\bLotto\s+(\d{1,2})\s*[–—:\-]?\s*(?:in\s+)?(\d{2,4})\s*(?:\([^)]{2,45}\)\s*)?giorni", d.get("testo") or "", re.I):
            lotti.setdefault(n, int(g))
    if len(set(lotti.values())) < 2:
        return out
    detti = {int(x) for x in re.findall(r"\b(\d{2,4})\s*giorni", json.dumps(RESOCONTI.get(cig) or {}, ensure_ascii=False))} & set(lotti.values())
    if len(detti) == 1:
        out["durata"] = {"giorni": detti.pop(), "frase": du.get("frase")}
    else:
        out.pop("durata")
    return out


def requisiti_gara(it):
    """Requisiti, date e tempi dai documenti scaricati (testi/AAAA/MM/GG/CIG/testi.json.gz)."""
    import glob
    cig = it.get("cig")
    if not cig:
        return {}
    if cig not in _REQ:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import requisiti as _R
        out = {}
        for f in sorted(glob.glob(f"testi/*/*/*/{cig}/testi.json.gz"), reverse=True)[:1]:
            try:
                docs = json.load(gzip.open(f, "rt"))
                out = _R.estrai(docs, it.get("valore"), it.get("cat"))
                out = _durata_del_lotto(out, docs, cig)
            except Exception as ex:
                print("  requisiti non letti", cig, ex)
        _REQ[cig] = out
    return _REQ[cig]


def concorrenza(a, it):
    """Chi vince più spesso e quante offerte arrivano: stesso ente e categoria, se no stessa provincia (ultimi 36 mesi)."""
    R, E = _indici()
    C = (R or {}).get("conc") or {}
    pv = prevalente(it)
    if not C or not pv:
        return None
    c = pv.replace(" ", "")
    ente = E.get(_nome(a.get("ente"))) or {}
    cf = a.get("cf_ente") or ente.get("cf")          # il codice fiscale dell'ente è nell'avviso: più sicuro del nome
    if "cf2prov" not in _IND:
        _IND["cf2prov"] = {v.get("cf"): v.get("prov") for v in E.values() if v.get("cf") and v.get("prov")}
    prov = ente.get("prov") or _IND["cf2prov"].get(cf)
    for sig, k, dove in (("E", cf, a.get("ente") or "questo ente"),
                         ("P", prov, f"in provincia di {titolo_ente(prov or '')}")):
        x = C.get(f"{sig}|{k}|{c}") if k else None
        if x:
            return {**x, "dove": dove, "livello": sig, "cat": c}
    return None


def blocco_concorrenza(co, rq):
    e = html.escape
    pezzi = []
    if co:
        top = co.get("top") or []
        li = "".join(f'<li><b>{e(titolo_ente(pubblico(t["v"])))}</b>: {t["n"]} gare vinte su {co["n"]}</li>' for t in top)
        quota = round(top[0]["n"] / co["n"] * 100) if top else 0
        giud = (f'Una sola impresa ha vinto il {quota}% delle gare: c\'è un concorrente forte.' if quota >= 40 else
                f'Vincitori molto diversi ({co["diversi"]} imprese su {co["n"]} gare): il mercato è aperto.'
                if co.get("diversi", 0) >= co["n"] * 0.7 else "")
        dove = ("di " + e(co["dove"])) if co["livello"] == "E" else e(co["dove"])
        pezzi.append(f'<h2>Contro chi giochi</h2><p class="uff">Ultimi 3 anni, gare {e(co["cat"])} {dove}: <b>{co["n"]} gare</b> di ogni procedura'
                     + (f', di solito arrivano <b>{int(co["off"])} offerte</b> (comprese le negoziate, dove offrono solo i pochi invitati: per le gare uguali a questa vale il numero indicato sopra nelle gare simili)' if co.get("off") else "") + '.</p>'
                     + (f'<p style="margin-top:6px">{e(giud)}</p>' if giud else "")
                     + (f'<p class="uff" style="margin-top:8px">Chi ha vinto più spesso:</p>'
                        f'<ul style="margin:4px 0 0;padding-left:20px;font-size:14px">{li}</ul>' if li else ""))
    else:   # la sezione resta, con il perché: una scheda non deve mai avere buchi muti
        pezzi.append('<h2>Contro chi giochi</h2><p class="uff">Negli ultimi 3 anni non risultano almeno 4 gare aggiudicate '
                     'della stessa categoria da questo ente o nella sua provincia: non c\'è uno storico affidabile dei vincitori. '
                     'Di solito vuol dire meno concorrenti abituali.</p>')
    es = (rq or {}).get("esclusione")
    if es and es.get("si"):
        pezzi.append('<p style="margin-top:10px"><b>Esclusione automatica delle offerte anomale</b>'
                     + (f' (metodo {e(es["metodo"])} dell\'allegato II.2)' if es.get("metodo") else "")
                     + ': sono escluse le offerte oltre la soglia di anomalia, calcolata sui ribassi di tutti i concorrenti. '
                       'Di solito vince chi resta appena sotto la soglia.</p>')
    return "".join(pezzi)


def blocco_senza_computo(it, a):
    """Gara con documenti ma senza analisi del computo: la scheda spiega perché, non lascia un buco."""
    import glob
    if not esito_documenti(it).startswith("ok"):
        return ""
    cig = it.get("cig") or ""
    tit = ((a.get("titolo") or "") + " " + (it.get("descr") or "")).lower()
    n = 0
    for f in sorted(glob.glob(f"testi/*/*/*/{cig}/testi.json.gz"), reverse=True)[:1]:
        try:
            n = len(json.load(gzip.open(f, "rt")))
        except Exception:
            pass
    ha_computo = False
    for f in glob.glob(f"testi/*/*/*/{cig}/computo.json.gz"):       # il file contiene anche gli elenchi prezzi: serve un computo vero
        try:
            ha_computo = ha_computo or any(d.get("tipo") == "computo" for d in json.load(gzip.open(f, "rt")))
        except Exception:
            pass
    primus = [x for x in (_RAPPORTI.get(cig) or {}).get("non_letti") or [] if re.search(r"\.(dcf|dcfx|pwe|xpwe|six)$", x, re.I)]
    if primus and not ha_computo:
        msg = ("L'ente ha pubblicato il computo nel formato del programma di contabilità lavori (" + ", ".join(dict.fromkeys(os.path.basename(x) for x in primus[:3]))
               + "): si apre con PriMus o un programma compatibile. Lo trovi tra i documenti della gara.")
    elif ha_computo:
        msg = ("Il computo metrico è tra i documenti di gara ma non si lascia leggere voce per voce (probabilmente è una scansione "
               "o una tabella in un formato non standard). Aprilo dal link ai documenti: lo ricontrolliamo ogni notte.")
    elif "accordo quadro" in tit:
        msg = (f"Accordo quadro: abbiamo letto {n} documenti e il computo metrico non c'è, perché i singoli lavori si definiscono "
               "dopo, con contratti applicativi. Per l'offerta contano l'elenco prezzi e il capitolato.")
    elif re.search(r"concession|partenariat|finanza di progetto|project financing|proposta progettuale", tit):
        msg = (f"Abbiamo letto {n} documenti: il computo metrico non c'è perché il progetto lo propone l'impresa "
               "(concessione o partenariato).")
    else:
        msg = (f"Abbiamo letto {n} documenti di gara e il computo metrico non è tra quelli pubblicati. Senza computo non si può "
               "valutare il margine: chiedilo alla stazione appaltante (è un elaborato obbligatorio del progetto esecutivo).")
    return (f'<div class="card" id="computo"><h2 style="margin-top:0;color:#007aff">Analisi del computo metrico</h2>'
            f'<p class="uff">{html.escape(msg)}</p></div>')


CLASSI_JS = json.dumps(CLASSI)

SEMAFORO_JS = r"""
(function(){
var D=__DATI__, CL=__CLASSI__;
function leggi(t){var o={};(t||'').toUpperCase().split(/[,;\/]+/).forEach(function(p){p=p.replace(/\s+/g,'');
 var m=p.match(/^(OG|OS)(\d{1,2})(-?[AB])?(?:-?(VIII|VII|VI|V|IV-?BIS|IV|III-?BIS|III|II|I))?$/);
 if(m){var c=m[1]+parseInt(m[2],10)+(m[3]?'-'+m[3].replace('-',''):'');o[c]=m[4]?m[4].replace('BIS','-BIS').replace('--','-'):null;}});return o;}
function lim(cl){return cl&&CL[cl]?CL[cl]*1.2:null;}
function eur(x){return Math.round(x).toLocaleString('it-IT')+' €';}
window.gpSoa=function(t){try{localStorage.setItem('gp_soa',t)}catch(e){};mostra(leggi(t),t);};
function nomi(L){return L.map(function(x){return x.c+(x.v?' ('+eur(x.v)+')':'')}).join(', ')}
function mostra(S,t){if(!Object.keys(S).length)return;var box=document.getElementById('sem'),note=[],col='g',tit=null,manca=[],P=null,copre=false;
 if(D.nosoa){col='y';tit='SOA non indicata: guarda i requisiti';note.push('I documenti letti non chiedono una classifica SOA per questa fase. Contano i requisiti scritti più sotto, alla voce «In breve».');}
 else{
 D.cats.forEach(function(x){var h=(x.c in S),l=h?lim(S[x.c]):null,ok=h&&(!x.imp||l===null||l>=x.imp);
  if(x.r==='prevalente'){P=x;
   if(D.tot&&D.tot<150000&&!ok){note.push('Prevalente '+x.c+': sotto i 150.000 € la SOA non serve, bastano i requisiti dell\'art. 28 (lavori analoghi, personale, attrezzatura).');}
   else if(!h){col='r';note.push('Non hai la categoria prevalente '+x.c+': puoi partecipare solo in raggruppamento (RTI) o con avvalimento.');}
   else if(!ok){if(col!=='r')col='y';tit='Sì, con un partner';note.push('Hai '+x.c+' ma la classifica '+S[x.c]+' non basta per '+eur(x.imp)+': serve un RTI o l\'avvalimento.');}
   else if(!x.imp&&l&&D.tot&&l<D.tot&&D.tot>=150000){col='y';tit='Da verificare: mancano gli importi';note.push('Hai '+x.c+' classifica '+S[x.c]+', fino a '+eur(l)+'. La gara vale '+eur(D.tot)+' in tutto e non sappiamo quanti sono di '+x.c+': controlla nel disciplinare.');}
   else note.push('Categoria prevalente '+x.c+': '+(S[x.c]?'coperta (classifica '+S[x.c]+(S[x.c]==='VIII'?', senza limite di importo':l?', fino a '+eur(l):'')+').':(x.imp?'ce l\'hai: controlla che la tua classifica, aumentata di un quinto, arrivi a '+eur(x.imp)+'.':'ce l\'hai.')));}
  else if(!ok)manca.push(x);
 });
 if(manca.length){var lp=P&&(P.c in S)?lim(S[P.c]):null,som=0,noti=!!(P&&P.v&&lp);copre=!!(lp&&D.tot&&lp>=D.tot);manca.forEach(function(x){if(!x.v)noti=false;else som+=x.v;});noti=noti||copre;
  var part=D.nosub||(noti&&!copre&&lp<P.v+som),n=nomi(manca);
  if(col==='g'){col='y';tit=part?'Sì, con un partner':noti?'Sì, con un subappalto':'Sì, ma controlla le scorporabili';}
  if(D.nosub)note.push('Non copri '+n+' e qui il subappalto non è ammesso: serve un raggruppamento o l\'avvalimento.');
  else if(part)note.push('Non copri '+n+' e la tua '+P.c+' non basta per coprire anche questi importi: serve un raggruppamento o l\'avvalimento.');
  else if(noti)note.push('Non copri '+n+', ma la tua '+P.c+(copre?' basta per l\'importo di tutta la gara':' basta anche per questi importi')+': puoi affidare quei lavori a un\'impresa qualificata in subappalto. Se il disciplinare lo prevede, dichiaralo nella domanda: spesso chi non lo scrive è escluso.');
  else note.push('Non copri '+n+'. Se la qualificazione è obbligatoria, serve un subappaltatore qualificato, un raggruppamento o l\'avvalimento: controlla il disciplinare.');}
 }
 if(D.sopr){var o=new Date(),g=o.getFullYear()+'-'+('0'+(o.getMonth()+1)).slice(-2)+'-'+('0'+o.getDate()).slice(-2),d=D.sopr.split('-').reverse().join('/');
  if(D.sopr<g){note.push('Il termine per il sopralluogo obbligatorio era il '+d+'. Se non l\'hai fatto, controlla nei documenti se puoi ancora partecipare.');if(col==='g'){col='y';tit='Controlla il sopralluogo: termine passato';}}
  else note.push('Sopralluogo obbligatorio entro il '+d+'.');}
 var st={g:['#e9f8ef','#1f9d55','Sì, puoi partecipare da solo'],y:['#fff6e5','#b45309',tit||'Sì, con un partner o un subappalto'],r:['#fdecea','#c2410c','Da solo no'+(P?': ti manca '+P.c:'')]}[col];
 box.style.display='block';box.style.background=st[0];
 var safe=function(s){return String(s).replace(/[<>&"]/g,'')};
 box.innerHTML='<div style="font-size:18px;font-weight:700;color:'+st[1]+'">● '+st[2]+'</div><div style="font-size:12px;color:#6e6e73;margin:2px 0 6px">Con le tue SOA: '+safe(t)+' · <a href="#" onclick="document.getElementById(\'sem-form\').style.display=\'block\';return false" style="color:#007aff">cambia</a></div>'+note.map(function(n){return '<div style="font-size:14px;margin-top:3px">'+safe(n)+'</div>'}).join('');
 document.getElementById('sem-form').style.display='none';}
var q=new URLSearchParams(location.search).get('soa');var t=q||(function(){try{return localStorage.getItem('gp_soa')}catch(e){return null}})();
if(q){try{localStorage.setItem('gp_soa',q)}catch(e){}}
if(t){document.getElementById('sem-in').value=t;mostra(leggi(t),t);}
})();
"""

ICS_JS = r"""
function gpIcs(){var E=__EV__,T=__TIT__,L=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//GaraPronta//IT"];
E.forEach(function(x,i){L.push("BEGIN:VEVENT","UID:"+x.d+i+"@garapronta","DTSTAMP:"+x.d,"DTSTART:"+x.d,"DURATION:PT1H","SUMMARY:"+x.t+" - "+T.replace(/[,;\n]/g," "),"BEGIN:VALARM","TRIGGER:-P2D","ACTION:DISPLAY","DESCRIPTION:"+x.t,"END:VALARM","END:VEVENT")});
L.push("END:VCALENDAR");var a=document.createElement("a");a.href=URL.createObjectURL(new Blob([L.join("\r\n")],{type:"text/calendar"}));a.download=__NOME__;a.click();}
"""


def _cl_min(imp):
    for k, lim in CLASSI.items():
        if imp and lim * 1.2 >= imp:
            return k
    return None


def classi_analisi(it):
    """{categoria: (classifica, importo)} scritte in chiaro nei documenti, dal punto 'Requisiti' dell'analisi. Se per la stessa
    categoria ci sono due classifiche (alternative) non se ne prende nessuna."""
    v = next((p.get("v") or "" for p in resoconto_certo(it)[0].get("punti") or [] if p.get("t") == "Requisiti"), "")
    out, doppie = {}, set()
    for z in re.split(_RX_CAT, v):
        m = re.match(r"(O[GS])\s?(\d{1,2})(?:\s?-\s?([AB]))?\b(.*)", z, re.S)
        if not m:
            continue
        c, coda = f"{m[1]}{int(m[2])}" + (f"-{m[3]}" if m[3] else ""), m[4]
        CLS = r"(VIII|VII|VI|IV[\s-]?(?:bis|BIS)|IV|V|III[\s-]?(?:bis|BIS)|III|II|I)"
        k = (re.match(r"((?:[^.;·]|\.(?=\d)){0,70}?)\b(?:[Cc]lassific\w+|[Cc]lasse|[Cc]lass\.|[Cc]l\.|CLASSIFICA|CLASSE|CL\.)\s*" + CLS + r"\b(.{0,45})", coda, re.S)
             or re.match(r"(\s*)" + CLS + r"(?=\s*(?:[,;.(·]|$|e\s*$|prevalente))(.{0,45})", coda, re.S))
        if not k:
            continue
        cl = re.sub(r"[\s-]?BIS", "-BIS", k[2].upper())
        i = re.search(r"(\d{1,3}(?:\.\d{3})+(?:,\d\d)?)\s*€|€\s*(\d{1,3}(?:\.\d{3})+(?:,\d\d)?)", k[1] + k[3])
        if c in out and out[c][0] != cl:
            doppie.add(c)
        out[c] = (cl, float((i[1] or i[2]).replace(".", "").replace(",", ".")) if i else None)
    return {c: x for c, x in out.items() if c not in doppie}


def completa_categorie(it):
    """A volte l'avviso ANAC riporta solo la prevalente (Palasport di Asti, 25/12/2026: OG 1, ma il disciplinare chiede anche OG 3, OS 13 e
    OS 28). Le altre si aggiungono solo se i loro importi, scritti nei documenti, sommati fanno l'importo della gara: così è certo che
    sono tutte le categorie dell'appalto e non un'alternativa."""
    it_cat = [c.replace(" ", "") for c in it.get("cat") or []]
    cl, val = classi_analisi(it), it.get("valore") or 0
    if not it_cat and it.get("natura") == "Lavori" and len(cl) == 1:       # avviso senza categorie: vale l'unica scritta nei documenti
        it["cat"] = [re.sub(r"(O[GS])", r"\1 ", c) for c in cl]
        return it
    if val and len(cl) > 1 and set(it_cat) < set(cl) and all(x[1] for x in cl.values()) and abs(sum(x[1] for x in cl.values()) - val) <= 0.005 * val:
        modello = (it.get("cat") or ["OG 1"])[0]
        it["cat"] = list(it.get("cat") or []) + [re.sub(r"(O[GS])", r"\1 ", c) if " " in modello else c for c in cl if c not in it_cat]
    return it


_RX_CAT = re.compile(r"(?=\bO[GS]\s?\d{1,2}(?:\s?-\s?[AB])?\b)")


def prevalente_scritta(it):
    """La categoria che i documenti chiamano prevalente ('OG1 classe VIII prevalente', 'prevalente OG3'); None se non è una sola."""
    v = next((p.get("v") or "" for p in resoconto_certo(it)[0].get("punti") or [] if p.get("t") == "Requisiti"), "")
    trovate, prima = set(), False
    for z in re.split(_RX_CAT, v):
        m = re.match(r"(O[GS])\s?(\d{1,2})(?:\s?-\s?([AB]))?\b(.*)", z, re.S)
        dopo = re.search(r"(?<!alla )(?<!della )(?<!nella )(?<!sola )prevalente\s*[:(]?\s*(?:è\s+(?:la\s+)?)?$", z, re.I)
        if m:
            c, coda = f"{m[1]}{int(m[2])}" + (f"-{m[3]}" if m[3] else ""), m[4][:dopo.start() - len(z)] if dopo else m[4]
            if prima or re.match(r"(?:(?!scorporabil|secondari|(?<!cl)(?<!class)\. )[\s\S]){0,60}?(?<!categoria )(?<!alla )(?<!della )(?<!nella )(?<!sola )\bprevalente\b", coda, re.I) \
                    or re.match(r"[^.;]{0,40}\(?(?:SOA |unica )?categoria prevalente", coda, re.I):
                trovate.add(c)
        prima = bool(dopo)
    return trovate.pop() if len(trovate) == 1 else None


def categorie_partecipa(it, rq):
    """Categorie con importi e classifiche, gli stessi per la scheda e per l'email. Ritorna (categorie, da dove vengono)."""
    v = it.get("valore") or 0
    cats = (rq or {}).get("categorie") or []
    da_doc = bool(cats)
    if not cats:
        pv = prevalente(it)
        lista = [c for c in (it.get("cat") or []) if re.match(r"^O[GS]", c.replace(" ", ""))]
        cats = [{"cat": c, "importo": (v if len(lista) == 1 else None), "ruolo": "prevalente" if c == pv else "scorporabile"} for c in lista]
    if not cats:
        return [], False
    # le classifiche scritte nei documenti valgono più di quelle calcolate dall'importo (negli accordi quadro l'ente ne chiede spesso una
    # più bassa) e riempiono le righe rimaste senza importo
    scala, letti, cats = list(CLASSI), classi_analisi(it), [dict(x) for x in cats]
    for x in cats:
        cl, imp = letti.get(x["cat"].replace(" ", "").upper()) or (None, None)
        if not cl or cl not in scala:
            continue
        # gare a lotti: la tabella letta in automatico può essere quella di un altro lotto (Rai Saxa Rubra), l'analisi è del lotto giusto
        if imp and (not v or imp <= v * 1.35) and (not x.get("importo") or abs(x["importo"] / imp - 1) > .01):
            x["importo"] = imp
        calc = _cl_min(x.get("importo"))
        if not calc or scala.index(cl) - scala.index(calc) not in (0, 1):
            x["cl"] = cl
        da_doc = da_doc or None
    return cats, da_doc


def dati_verdetto(a, it, rq, cats):
    so = (rq or {}).get("sopralluogo") or {}
    return {"tot": it.get("valore") or 0, "cats": [{"c": x["cat"].replace(" ", ""), "imp": {**CLASSI, "VIII": 18_600_000}.get(x.get("cl")) or x.get("importo"), "v": x.get("importo"), "r": x["ruolo"]} for x in cats],
            "sopr": f"{so['termine']:%Y-%m-%d}" if so.get("obbligatorio") and so.get("termine") else None, "nosub": ((rq or {}).get("subappalto") or {}).get("ammesso") is False,
            # avvisi di partenariato con importo simbolico (0,01 €): i documenti letti non chiedono una classifica SOA per proporsi
            "nosoa": bool(0 < (it.get("valore") or 0) < 1000 and (RESOCONTI.get(it.get("cig") or "") or {}).get("punti"))}


def verdetto(D, S, oggi):
    """g = da solo, y = con subappalto, partner o un controllo, r = manca la prevalente. S = {categoria: classifica o None}.
    Stessa logica di SEMAFORO_JS: tools/prova_verdetto.py controlla che diano sempre lo stesso esito."""
    lim = lambda c: CLASSI[S[c]] * 1.2 if S.get(c) in CLASSI else None
    basta = lambda x: x["c"] in S and (not x["imp"] or lim(x["c"]) is None or lim(x["c"]) >= x["imp"])
    prev = next((x for x in D["cats"] if x["r"] == "prevalente"), None)
    piccola = 0 < (D["tot"] or 0) < 150_000
    if D.get("nosoa"):
        return "y", "SOA non indicata: guarda i requisiti", []
    manca = [x for x in D["cats"] if x["r"] != "prevalente" and not basta(x)]
    if prev and not basta(prev) and not piccola:
        return ("r", "Da solo no: ti manca " + prev["c"], [prev] + manca) if prev["c"] not in S else ("y", "Sì, con un partner", [prev] + manca)
    lp = lim(prev["c"]) if prev and prev["c"] in S else None
    copre = bool(lp and D["tot"] and lp >= D["tot"])          # la prevalente basta per l'intera gara: gli importi delle altre non contano
    if prev and lp and not prev["imp"] and not copre and not piccola:
        return "y", "Da verificare: mancano gli importi", [prev] + manca
    if manca:
        noti = bool(prev and lp and (copre or prev["v"] and all(x["v"] for x in manca)))
        if D["nosub"] or (noti and not copre and lp < prev["v"] + sum(x["v"] for x in manca)):
            return "y", "Sì, con un partner", manca
        return ("y", "Sì, con un subappalto", manca) if noti else ("y", "Sì, ma controlla le scorporabili", manca)
    if D["sopr"] and D["sopr"] < oggi:
        return "y", "Controlla il sopralluogo: termine passato", manca
    return "g", "Sì, puoi partecipare da solo", manca


def blocco_partecipa(a, it, rq):
    """Card 'Puoi partecipare?': requisiti dai documenti + semaforo calcolato nel browser con le SOA dell'impresa (?soa=OG3-II,...)."""
    e = html.escape
    v = it.get("valore") or 0
    cats, da_doc = categorie_partecipa(it, rq)
    if not cats:
        return ""
    righe = "".join(f'<tr><td><b>{e(x["cat"])}</b>{" · prevalente" if x["ruolo"] == "prevalente" else (" · scorporabile" if x["ruolo"] == "scorporabile" else "")}</td>'
                    f'<td style="text-align:right">{euro(x["importo"]) if x.get("importo") else "—"}</td>'
                    f'<td style="text-align:right">{e(x.get("cl") or _cl_min(x.get("importo")) or "—")}</td></tr>' for x in cats)
    extra = []
    so = (rq or {}).get("sopralluogo")
    if so:
        extra.append(("Sopralluogo", ("<b style='color:#c2410c'>obbligatorio</b>" + (f" entro il {so['termine']:%d/%m/%Y}" if so.get("termine") else ""))
                      if so["obbligatorio"] else "non obbligatorio"))
    if ((rq or {}).get("subappalto") or {}).get("ammesso") is False:
        extra.append(("Subappalto", "<b style='color:#c2410c'>non ammesso</b>"))
    if ((rq or {}).get("avvalimento") or {}).get("ammesso") is False:
        extra.append(("Avvalimento", "<b style='color:#c2410c'>limitato</b>: leggi il disciplinare, spesso vale solo per alcune categorie"))
    ga = (rq or {}).get("garanzia")
    if ga:
        extra.append(("Garanzia provvisoria", "non richiesta" if not ga["perc"] else f"{virgola(ga['perc'])}% dell'importo (circa {euro(v * ga['perc'] / 100)})"))
    tab_extra = "".join(f"<tr><th>{t}</th><td>{h}</td></tr>" for t, h in extra)
    dati = json.dumps(dati_verdetto(a, it, rq, cats))
    sotto = ("Sotto i 150.000 € la SOA non è obbligatoria: bastano i requisiti semplificati dell'art. 28 dell'allegato II.12 "
             "(lavori analoghi negli ultimi 5 anni, costo del personale, attrezzatura)." if 1000 <= v < 150_000 else
             "L'importo nell'avviso è solo simbolico: le classifiche SOA saranno scritte nel bando che seguirà." if 0 < v < 1000 else
             "Con la SOA si partecipa fino alla propria classifica aumentata di un quinto (allegato II.12): la classifica minima tiene già conto di questo aumento.")
    fonte = "dalla tabella delle lavorazioni del disciplinare" if da_doc else "dall'avviso ANAC, classifiche dai documenti di gara" if da_doc is None else "dall'avviso ANAC: gli importi delle singole categorie non sono stati letti dai documenti"
    js = SEMAFORO_JS.replace("__DATI__", dati).replace("__CLASSI__", CLASSI_JS)
    return f"""<div class="card" id="partecipa"><h2 style="margin-top:0;color:#007aff">Puoi partecipare?</h2>
<div id="sem" style="display:none;border-radius:16px;padding:14px 16px;margin:6px 0 14px"></div>
<div id="sem-form" style="margin:4px 0 14px;font-size:14px">Scrivi le tue SOA per vedere subito se puoi partecipare:<br>
<input id="sem-in" placeholder="es. OG3-III, OS21-I" style="font:inherit;padding:8px 12px;border:1px solid #d2d2d7;border-radius:10px;width:220px;margin:6px 6px 0 0">
<button onclick="gpSoa(document.getElementById('sem-in').value)" style="font:inherit;font-weight:600;background:#007aff;color:#fff;border:0;border-radius:10px;padding:8px 14px">Controlla</button></div>
<table class="u"><tr><th>Categoria richiesta</th><th style="text-align:right">Importo</th><th style="text-align:right">Classifica minima</th></tr>{righe}</table>
<p class="uff" style="margin-top:8px;font-size:12px">Categorie {fonte}. {sotto}</p>
{'<p style="color:#b45309;font-size:13px;margin-top:6px">Classifiche ' + VERIFICA_TXT + '</p>' if "soa" in campi_in_verifica(it.get("cig")) else ''}
{f'<table style="margin-top:10px">{tab_extra}</table>' if tab_extra else ''}
<script>{js}</script></div>"""


def blocco_date(a, it, rq):
    """Date che contano (con 'aggiungi al calendario') e tempi del cantiere."""
    e = html.escape
    v = it.get("valore") or 0
    righe, ev = [], []
    so = (rq or {}).get("sopralluogo") or {}
    if so.get("obbligatorio") and so.get("termine"):
        righe.append(("Sopralluogo obbligatorio entro", so["termine"]))
        ev.append(("Sopralluogo obbligatorio", so["termine"]))
    ch = (rq or {}).get("chiarimenti") or {}
    d_off, _ = giorni_a(scad_di(it, a) or "")
    ver = campi_in_verifica(it.get("cig"))
    if d_off and "ora" in ver:
        d_off = datetime(d_off.year, d_off.month, d_off.day)
    if "scadenza" in ver:
        d_off = None
    if "date" in ver:
        righe, ev, ch = [], [], {}
    if ch.get("termine"):
        righe.append(("Ultimo giorno per i chiarimenti", ch["termine"]))
        ev.append(("Ultimo giorno chiarimenti", ch["termine"]))
    elif ch.get("giorni_prima") and d_off:
        t = d_off - timedelta(days=ch["giorni_prima"])
        righe.append((f"Chiarimenti ({ch['giorni_prima']} giorni prima della scadenza)", t))
        ev.append(("Ultimo giorno chiarimenti", t))
    if d_off:
        from zoneinfo import ZoneInfo
        d_off = d_off.astimezone(ZoneInfo("Europe/Rome")).replace(tzinfo=None) if d_off.tzinfo else d_off
        righe.append(("Scadenza dell'offerta", d_off))
        ev.append(("Scadenza offerta", d_off))
    oggi = datetime.now()

    def fmt(d):
        resto = (d.date() - oggi.date()).days
        q = "passata" if resto < 0 else ("oggi" if resto == 0 else f"tra {resto} giorni")
        ora = f" ore {d:%H:%M}" if (d.hour or d.minute) else ""
        return f'{d:%d/%m/%Y}{ora} <span style="color:{"#c2410c" if 0 <= resto <= 5 else "#86868b"}">· {q}</span>'
    tab = "".join(f"<tr><th>{e(t)}</th><td>{fmt(d)}</td></tr>" for t, d in sorted(righe, key=lambda x: x[1].replace(tzinfo=None)))
    tab += "".join(f'<tr><th>{t}</th><td style="color:#b45309">{VERIFICA_TXT}</td></tr>' for k, t in
                   (("scadenza", "Scadenza dell'offerta"), ("ora", "Ora della scadenza"), ("date", "Chiarimenti e sopralluogo")) if k in ver)
    tempi = []
    du = (rq or {}).get("durata")
    if "durata" in ver:
        tempi.append(("Durata dei lavori", VERIFICA_TXT))
    elif du:
        if du.get("quadro"):
            tempi.append(("Durata del contratto", f'{du["mesi"]} mesi ({du["quadro"]}: i tempi dei singoli lavori sono nei suoi ordini)'))
        else:
            tempi.append(("Durata dei lavori", f'{du["giorni"]} giorni' + (f' · circa {euro(v / du["giorni"])} di lavori al giorno' if v else "")))
    pe = (rq or {}).get("penale")
    if pe:
        tempi.append(("Penale per ritardo", f'{virgola(pe["per_mille"])}‰ dell\'importo al giorno' + (f' · circa {euro(v * pe["per_mille"] / 1000)} per ogni giorno' if v else "")))
    an = (rq or {}).get("anticipazione")
    if an:
        tempi.append(("Anticipazione", "non prevista" if not an["perc"] else
                      f'{virgola(an["perc"])}% del contratto' + (f' · circa {euro(v * an["perc"] / 100)} all\'avvio dei lavori' if v else "")))
    tab_t = "".join(f"<tr><th>{e(t)}</th><td>{h}</td></tr>" for t, h in tempi)
    if not tab and not tab_t:
        return ""
    btn = ""
    if ev:
        js = (ICS_JS.replace("__EV__", json.dumps([{"t": t, "d": d.strftime("%Y%m%dT%H%M00")} for t, d in ev]))
              .replace("__TIT__", json.dumps(pulito(a.get("titolo") or it.get("descr") or "Gara")[:80] + " · CIG " + (it.get("cig") or "")))
              .replace("__NOME__", json.dumps(f"gara-{it.get('cig') or ''}.ics")))
        btn = ('<button onclick="gpIcs()" style="font:inherit;font-weight:600;background:#f0f0f3;color:#1d1d1f;border:0;border-radius:99px;'
               f'padding:10px 18px;margin-top:12px">Aggiungi le date al calendario</button><script>{js}</script>')
    return f"""<div class="card" id="date"><h2 style="margin-top:0;color:#007aff">Date e tempi</h2>
{f'<table>{tab}</table>' if tab else ''}{btn}
{f'<h2>Il cantiere</h2><table>{tab_t}</table>' if tab_t else '<h2>Il cantiere</h2><p class="uff">Durata dei lavori, penale e anticipazione non risultano nei documenti scaricati: chiedile alla stazione appaltante prima di fare l\'offerta.</p>'}
<p class="f" style="text-align:left;margin-top:12px">Letto in automatico dal disciplinare e dagli altri documenti di gara: controlla sempre le date sui documenti ufficiali.</p></div>"""


def _arrivo():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import arrivo
    return arrivo


def badge_arrivo(it, email=True):
    """La gara era tra i lavori in arrivo segnalati da GaraPronta?"""
    try:
        m = _arrivo().segnalato(it.get("cup"))
    except Exception:
        return ""
    if not m:
        return ""
    t = f"Era tra i lavori in arrivo da {_arrivo().mese_it(m)}"
    if email:
        return f'<div style="font-size:12px;color:#1f7a45;margin-top:8px">🔭 {t}: l\'ente lo aveva già finanziato.</div>'
    return f'<p style="margin:8px 0 0;color:#1f7a45;font-size:14px">🔭 {t}: l\'ente lo aveva già finanziato.</p>'


def url_scheda(it):
    return f"{SITE}g/{it.get('cig')}.html"



def scrivi_csv_computo(cig, ac, anno):
    """Computo aggiornato in CSV (separatore ; e virgola decimale, si apre in Excel): g/computo/CIG.csv."""
    el = (ac.get("aggiornato") or {}).get("elenco") or []
    if not cig or not el:
        return None
    import csv as _csv
    os.makedirs("g/computo", exist_ok=True)
    v = lambda x: "" if x is None else str(round(x, 2)).replace(".", ",")
    with open(f"g/computo/{cig}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = _csv.writer(f, delimiter=";")
        w.writerow(["N.", "Codice", "Nuovo prezzo", "Descrizione", "UM", "Quantità", "Prezzo progetto", "Importo progetto",
                    "Prezzo prezzario in vigore", "Come trovato", "Codice prezzario in vigore", "Differenza %", "Importo a prezzi di oggi",
                    "Voce simile 1", "Prezzo simile 1", "Voce simile 2", "Prezzo simile 2", "Voce simile 3", "Prezzo simile 3"])
        for r in el:
            sim = r.get("simili") or []
            riga = [r["n"], r["cod"], "sì" if r["np"] else "", r["descr"], r["um"], v(r["qta"]), v(r["prezzo"]), v(r["imp"]),
                    v(r.get("p_oggi")), {"codice": "stesso codice", "simile": "voce più simile"}.get(r.get("fonte"), "") + (" (da verificare)" if r.get("verifica") else ""),
                    r.get("cod_oggi", ""), v(r.get("diff")), v(r.get("imp_oggi"))]
            for x in sim[:3]:
                riga += [f'{x["cod"]} - {x["descr"][:200]}', v(x["prezzo"])]
            w.writerow(riga)
    return f"{SITE}g/computo/{cig}.csv"

def pagina_gara(a, it, tipo):
    """Scheda web completa della gara (si apre da 'Leggi tutto' nell'email)."""
    if (it.get("natura") or "").lower() != "lavori":        # impianti-manutenzioni e servizi tecnici hanno la loro scheda
        import pag_settori
        return pag_settori.pagina(a, it, tipo)
    completa_categorie(it)
    res, avviso_doc = resoconto_certo(it)
    ufficiale = pulito(a.get("titolo") or it.get("descr") or "Lavori")
    descr = pulito(it.get("descr") or "")
    titolo = res.get("titolo") or ufficiale
    luogo = " · ".join(x for x in [it.get("istat") and str(it["istat"]).title(), regione(it)] if x)
    d, gg = giorni_a(scad_di(it, a) or "")
    scad = f"{d:%d/%m/%Y %H:%M}" + (f" · tra {gg} giorni" if gg is not None and gg >= 0 else "") if d else "Non indicata"
    ver = campi_in_verifica(it.get("cig"))
    if "scadenza" in ver:
        scad = "in verifica · controlla sul portale dell'ente"
    elif d and ("ora" in ver or (d.hour, d.minute) == (0, 0)):
        scad = f"{d:%d/%m/%Y}" + (" · ora in verifica" if "ora" in ver else "") + (f" · tra {gg} giorni" if gg is not None and gg >= 0 else "")
    e = html.escape
    punti = "".join(f'<tr><th>{e(p.get("t",""))}</th><td>{e(p.get("v",""))}'
                    f'{("<small>" + e(p["fonte"]) + "</small>") if p.get("fonte") else ""}</td></tr>'
                    for p in res.get("punti") or [])
    att = "".join(f"<li>{e(x)}</li>" for x in res.get("attenzione") or [])
    blocco_descr = f'<h2>Descrizione</h2><p>{e(descr)}</p>' if descr and descr.lower() not in ufficiale.lower() else ""
    blocco_partner = ""
    sezioni = []
    for c in [x for x in (it.get("cat") or []) if x != prevalente(it)][:4]:
        ps, prov = partner_per(a, c, 8)
        if ps:
            r = "".join(f'<tr><td>{e(titolo_ente(pubblico(p["nome"])))}</td><td>{e(p["cl"] or "")}</td>'
                        f'<td style="text-align:right">{p["vc"]}</td><td style="text-align:right">{p["v"]}</td></tr>' for p in ps)
            sezioni.append(f'<h2>{e(c.replace(" ", ""))}{(" · provincia di " + e(titolo_ente(prov))) if prov else ""}</h2>'
                           f'<table class="u"><tr><th>Impresa</th><th>Classifica</th><th>Gare {e(c.replace(" ", ""))} vinte</th><th>Gare vinte in tutto</th></tr>{r}</table>')
    if sezioni:
        blocco_partner = ('<div class="card" id="partner"><h2 style="margin-top:0;color:#007aff">Trova partner per le altre categorie</h2>'
                          '<p class="uff">Imprese con attestazione SOA in corso di validità nelle categorie richieste dalla gara oltre alla prevalente, '
                          'vicino all\'ente. Utili per un raggruppamento (RTI) o per l\'avvalimento.</p>' + "".join(sezioni) +
                          f'<p class="f" style="text-align:left;margin-top:12px">Fonte: attestazioni SOA e aggiudicazioni {anni_txt()} (ANAC, CC BY-SA 4.0).</p></div>')
    ac = analisi_computo(it)
    st = storico(a, it)
    rq = requisiti_gara(it)
    co = concorrenza(a, it)
    lav = lavorazioni(res, ac, 6)
    blocco_lav = ""
    if lav:
        righe = "".join(
            f'<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:12px;font-size:14px">'
            f'<span>{e(c)}</span><b>{(virgola(q) + "%") if q else ""}</b></div>'
            + (f'<div style="height:6px;background:#f0f0f3;border-radius:3px;margin-top:4px"><div style="height:6px;width:{min(100, q)}%;background:#007aff;border-radius:3px"></div></div>' if q else "")
            + '</div>' for c, q in lav)
        fonte = "letto dai documenti di gara" if res.get("lavorazioni") else "dalle voci più pesanti del computo metrico"
        blocco_lav = f'<h2>Lavorazioni principali</h2><p class="uff" style="font-size:12px">% sull\'importo dei lavori · {fonte}</p>{righe}'
    blocco_comp = ""
    if ac and ac.get("affidabile") is False:
        # lettura non verificata: niente totali, pesi o confronti presentati come veri; solo le voci lette, una per una
        lette = sorted(ac.get("_voci") or [], key=lambda v: -(v.get("imp") or 0))[:8]
        rr = "".join(f'<tr><td><b>{e(nome_voce(v["descr"]) or "—")}</b><small>{e(v.get("cod") or "")}</small></td>'
                     f'<td style="text-align:right;white-space:nowrap">{virgola(round(v["qta"], 1)) if v.get("qta") else ""} {e(v.get("um") or "")}</td>'
                     f'<td style="text-align:right">{euro2(v["prezzo"]) if v.get("prezzo") else ""}</td>'
                     f'<td style="text-align:right"><b>{euro(v["imp"])}</b></td></tr>' for v in lette)
        blocco_comp = (f'<div class="card" id="computo"><h2 style="margin-top:0;color:#007aff">Analisi del computo metrico</h2>'
                       f'<p style="color:#c2410c;font-size:14px"><b>Lettura da verificare:</b> {e(ac.get("motivo_lettura") or "")}. '
                       f'Per non darti numeri sbagliati non mostriamo totali, pesi e confronti: apri il computo dai documenti di gara.</p>'
                       + (f'<h2>Alcune voci lette</h2><div style="overflow-x:auto"><table class="u"><tr><th>Lavorazione</th><th>Quantità</th>'
                          f'<th>Prezzo</th><th>Importo</th></tr>{rr}</table></div>' if rr else "") + '</div>')
    elif ac:
        pz = ac["prezzari"][0] if ac["prezzari"] else None
        if pz and pz["anno"] >= 2026:
            nota_pz = f'Prezzi dal prezzario <b>{e(pz["regione"])} {pz["anno"]}</b>, quello in vigore ({pz["quota"]}% dell\'importo).'
        elif pz:
            nota_pz = (f'<span style="color:#c2410c">Prezzi dal prezzario <b>{e(pz["regione"])} {pz["anno"]}</b> ({pz["quota"]}% dell\'importo): '
                       f'sono di {2026 - pz["anno"]} {"anno" if 2026 - pz["anno"] == 1 else "anni"} fa: sotto trovi ogni voce confrontata con il prezzario in vigore.</span>')
        else:
            nota_pz = "Prezzario di riferimento non riconosciuto dai codici delle voci."
        cf_ = ac.get("confronto") if not (ac.get("aggiornato") or {}).get("diff") is not None else None
        if cf_:
            verso = "sotto" if cf_["diff"] < 0 else "sopra"
            colore = "#c2410c" if cf_["diff"] <= -3 else ("#1f9d55" if cf_["diff"] >= 3 else "#1d1d1f")
            giud = (f"in linea con il prezzario in vigore" if abs(cf_["diff"]) < 1 else f"<b>{virgola(abs(cf_['diff']))}% {verso}</b> il prezzario in vigore")
            nota_pz += (f'<br><span style="color:{colore}">Confronto voce per voce: sulle {cf_["voci"]} voci confrontabili '
                        f'({euro(cf_["importo"])}) i prezzi del progetto sono {giud}.</span>') if pz else ""
        nota_np = ""
        if ac["np_quota"] >= 15:
            nota_np = (f'<p style="margin-top:8px"><b>{ac["np_quota"]}% dell\'importo è in nuovi prezzi</b> (voci fuori prezzario, prezzate dal progettista con '
                       f'un\'analisi): è lì che si gioca il margine. Controlla l\'elenco prezzi e le analisi dei nuovi prezzi.</p>')
        ag = ac.get("aggiornato") or {}
        el = ag.get("elenco") or []
        anno_pz = pz["anno"] if pz else None
        nota_agg = ""
        if ag.get("diff") is not None and ag.get("coperto", 0) >= 50:
            verso = "sotto" if ag["diff"] < 0 else "sopra"
            nota_agg = (f'<p style="margin-top:8px"><b>Computo a prezzi 2026: {euro(ag["totale_oggi"])}</b> contro {euro(ag["totale"])} del progetto: '
                        f'i prezzi del progetto sono <b>{virgola(abs(ag["diff"]))}% {verso}</b> quelli di oggi '
                        f'(calcolato sul {ag["coperto"]}% dell\'importo, voce per voce).</p>')
        # nuovi prezzi e voci senza codice: le 3 voci più simili del prezzario in vigore
        senza = [r for r in el if (r["np"] or not r["fonte"]) and r.get("simili")]
        r_sim = ""
        for r in senza[:25]:
            sims = "".join(f'<div style="margin-top:4px">{e(frase(x["descr"])[:110])}<small>{e(x["cod"])} · somiglianza {round(x["sim"] * 100)}%</small></div>'
                           f'' for x in r["simili"])
            prezzi = "".join(f'<div style="margin-top:4px;text-align:right">{euro2(x["prezzo"])}<small>{(("−" if r["prezzo"] < x["prezzo"] else "+") + str(round(abs(r["prezzo"] / x["prezzo"] - 1) * 100)) + "% il progetto") if r["prezzo"] and x["prezzo"] else ""}</small></div>' for x in r["simili"])
            r_sim += (f'<tr><td><b>{e(frase(r["descr"])[:120])}</b><small>{e(r["cod"] or "senza codice")}{" · NP" if r["np"] else ""} · {euro2(r["prezzo"])}/{e(r["um"])} · {euro(r["imp"])}</small></td>'
                      f'<td>{sims}</td><td>{prezzi}</td></tr>')
        if r_sim:
            nota_np += ('<h2>Nuovi prezzi: le voci più simili del prezzario in vigore</h2><p class="uff">Per ogni voce fuori prezzario, le 3 voci del prezzario '
                        f'{e(pz["regione"]) if pz else ""} in vigore più vicine per descrizione, misure e unità di misura. Servono a capire se il nuovo prezzo è in linea: '
                        'la somiglianza è calcolata in automatico, controlla sempre l\'analisi del nuovo prezzo.</p>'
                        f'<div style="overflow-x:auto"><table class="u"><tr><th>Voce del progetto</th><th>Voci simili del prezzario</th><th>Prezzo</th></tr>{r_sim}</table></div>')
        # tutte le voci, nell'ordine del computo
        def _cella_oggi(r):
            if not r.get("p_oggi"):
                return '<td style="text-align:right;color:#86868b">—</td><td></td>'
            seg = "≈ " if r["fonte"] == "simile" else ""
            col = "#c2410c" if (r.get("diff") or 0) <= -3 else ("#1f9d55" if (r.get("diff") or 0) >= 3 else "#1d1d1f")
            dif = ("da verificare" if r.get("verifica") else f'{"+" if r["diff"] > 0 else ""}{virgola(r["diff"])}%')
            return (f'<td style="text-align:right">{seg}{euro2(r["p_oggi"])}</td>'
                    f'<td style="text-align:right;color:{col}">{dif}</td>')
        mo, si = ac.get("manodopera"), ac.get("sicurezza")

        righe = "".join(
            f'<tr><td style="color:#86868b">{r["n"]}</td><td>{e(frase(r["descr"])[:140] or "—")}<small>{e(r["cod"])}{" · NP" if r["np"] else ""}</small></td>'
            f'<td style="text-align:right;white-space:nowrap">{virgola(round(r["qta"], 2)) if r["qta"] else ""} {e(r["um"])}</td>'
            f'<td style="text-align:right">{euro2(r["prezzo"]) if r["prezzo"] else ""}</td>{_cella_oggi(r)}'
            f'<td style="text-align:right"><b>{euro(r["imp"])}</b></td><td style="text-align:right">{virgola(round(r["imp"] / ac["totale"] * 100, 1)) if ac["totale"] else ""}%</td></tr>'
            for r in el)
        csv_url = scrivi_csv_computo(it.get("cig"), ac, anno_pz)

        # costo del lavoro e sicurezza
        nota_lav = ""
        if mo or si:
            pezzi = []
            if mo:
                pezzi.append(f'<b>costi della manodopera {euro(mo["importo"])}</b> ({virgola(mo["quota"])}% dei lavori): scorporati dall’importo soggetto a ribasso (art. 41, comma 14, del codice), '
                             f'salvo dimostrare un costo più basso grazie a un\'organizzazione aziendale più efficiente')
            if si:
                pezzi.append(f'<b>costi della sicurezza {euro(si["importo"])}</b>, pagati per intero e fuori dal ribasso')
            nota_lav = (f'<h2>Costo del lavoro e sicurezza</h2><p>{"; ".join(pezzi)}.</p>'
                        f'<p class="uff" style="font-size:12px;margin-top:4px">Fonte: {e((mo or si)["fonte"])}.</p>')

        # voci da guardare: prezzi del progetto contro il prezzario in vigore (fatti, non stime di margine)
        pes = [r for r in el if r.get("diff") is not None and not r.get("verifica") and ac["totale"] and r["imp"] / ac["totale"] >= 0.02]
        rischio = sorted([r for r in pes if r["diff"] <= -5], key=lambda r: r["diff"])[:4]
        buone = sorted([r for r in pes if r["diff"] >= 5], key=lambda r: -r["imp"])[:3]
        np_bassi = [r for r in el if (r["np"] or not r["fonte"]) and r.get("simili") and r["prezzo"]
                    and r["simili"][0]["prezzo"] and r["prezzo"] and r["prezzo"] > 0 and r["prezzo"] < 0.85 * r["simili"][0]["prezzo"] and r["simili"][0]["sim"] >= 0.3]
        nota_rischi = ""
        if rischio or buone or np_bassi:
            li = "".join(f'<li><b>{e(nome_voce(r["descr"]))}</b> ({virgola(round(r["imp"] / ac["totale"] * 100, 1))}% dell\'importo): pagata '
                         f'{euro2(r["prezzo"])} contro {euro2(r["p_oggi"])} del prezzario in vigore (<b>{virgola(r["diff"])}%</b>)</li>' for r in rischio)
            li += "".join(f'<li><b>{e(nome_voce(r["descr"]))}</b> (nuovo prezzo): {euro2(r["prezzo"])}/{e(r["um"])}, '
                          f'<b>{round((1 - r["prezzo"] / r["simili"][0]["prezzo"]) * 100)}% sotto</b> la voce più simile del prezzario '
                          f'({euro2(r["simili"][0]["prezzo"])}): controlla l\'analisi del prezzo</li>' for r in np_bassi[:3])
            lb = "".join(f'<li><b>{e(nome_voce(r["descr"]))}</b> ({virgola(round(r["imp"] / ac["totale"] * 100, 1))}%): pagata '
                         f'{virgola(r["diff"])}% sopra il prezzario in vigore</li>' for r in buone)
            nota_rischi = ('<h2>Voci da guardare</h2><p class="uff">Lavorazioni che pesano almeno il 2% dell\'importo, con il prezzo del progetto confrontato col prezzario in vigore.</p>'
                           + (f'<p style="margin-top:8px;color:#c2410c"><b>Pagate meno di oggi</b></p><ul class="att" style="margin:4px 0 0;padding-left:20px">{li}</ul>' if li else "")
                           + (f'<p style="margin-top:8px;color:#1f9d55"><b>Pagate più di oggi</b></p><ul style="margin:4px 0 0;padding-left:20px;font-size:14px">{lb}</ul>' if lb else ""))

        # quantità del computo diverse da quelle della relazione
        nota_q = ""
        if ac.get("quantita"):
            li = "".join(f'<li><b>{e(nome_voce(x["descr"]))}</b>: computo {virgola(round(x["computo"], 1))} {e(x["um"])}, relazione '
                         f'{virgola(round(x["relazione"], 1))} {e(x["um"])} ({"+" if x["scarto"] > 0 else ""}{x["scarto"]}%)'
                         f'<small>«{e(x["frase"][:180])}»</small></li>' for x in ac["quantita"])
            nota_q = ('<h2>Quantità da controllare</h2><p class="uff">Voci principali la cui quantità nel computo è molto diversa da quella scritta nella relazione '
                      f'tecnica. Può essere un errore del progetto (a favore o contro): vale la pena verificarlo prima di offrire.</p><ul class="att" style="padding-left:20px">{li}</ul>')

        # le voci con più peso (dove sta l'importo): prime 5 per importo
        top_v = sorted([r for r in el if r.get("imp")], key=lambda r: -r["imp"])[:5]
        top_voci = ""
        if top_v and ac["totale"]:
            rr = "".join(
                f'<tr><td><b>{e(nome_voce(r["descr"]) or "—")}</b><small>{e(r["cod"] or "")}{" · NP" if r["np"] else ""}</small></td>'
                f'<td style="text-align:right;white-space:nowrap">{virgola(round(r["qta"], 1)) if r["qta"] else ""} {e(r["um"])}</td>'
                f'<td style="text-align:right">{euro2(r["prezzo"]) if r["prezzo"] else ""}</td>{_cella_oggi(r)}'
                f'<td style="text-align:right"><b>{euro(r["imp"])}</b></td>'
                f'<td style="text-align:right"><b>{virgola(round(r["imp"] / ac["totale"] * 100, 1))}%</b></td></tr>' for r in top_v)
            quota = round(sum(r["imp"] for r in top_v) / ac["totale"] * 100)
            top_voci = (f'<h2>Le voci che pesano di più</h2><p class="uff">Queste {len(top_v)} voci valgono il <b>{quota}%</b> del computo: '
                        f'è qui che conviene controllare prezzi e quantità.</p><div style="overflow-x:auto"><table class="u"><tr><th>Lavorazione</th>'
                        f'<th>Quantità</th><th>Prezzo progetto</th><th>Prezzo {anno_pz and 2026 or "oggi"}</th><th>Differenza</th><th>Importo</th><th>Peso</th></tr>{rr}</table></div>')
        blocco_comp = f"""<div class="card" id="computo"><h2 style="margin-top:0;color:#007aff">Analisi del computo metrico</h2>
{('<p style="color:#c2410c;font-size:14px;margin:0 0 10px"><b>Attenzione:</b> il computo dei lavori pubblicato non è leggibile in automatico '
  '(o non è tra i documenti scaricati). Qui sotto c\'è il <b>computo dei costi della sicurezza</b>, non quello dei lavori.</p>') if ac.get('solo_sicurezza') else ''}
<div class="imp">{euro(ac['totale'])}</div><p class="uff">{ac['voci']} voci lette dal computo {'dei costi della sicurezza' if ac.get('solo_sicurezza') else 'metrico estimativo'} · le prime 3 lavorazioni valgono il <b>{ac['top3_quota']}%</b> dell'importo.</p>
<p style="margin-top:8px">{nota_pz}</p>{nota_agg}{top_voci}{nota_lav}{nota_rischi}{nota_np}
<details style="margin-top:22px"><summary style="cursor:pointer;font-size:17px;font-weight:650;list-style:none">Voci complete del computo ({len(el)}) <span style="color:#007aff">▸</span></summary>
<p class="uff" style="margin-top:8px">Nell'ordine del progetto, col prezzo del prezzario in vigore accanto: stesso codice, oppure <b>≈</b> la voce più simile se il codice non c'è.
In rosso le voci pagate meno di oggi, in verde quelle pagate di più.{f' <a href="{csv_url}">Scarica il computo aggiornato (Excel/CSV)</a>' if csv_url else ''}</p>
<div style="overflow-x:auto"><table class="u"><tr><th>N.</th><th>Lavorazione</th><th>Quantità</th><th>Prezzo progetto</th><th>Prezzo {anno_pz and 2026 or "oggi"}</th><th>Differenza</th><th>Importo</th><th>Peso</th></tr>{righe}</table></div>
</details>
<p class="f" style="text-align:left;margin-top:12px">Letto in automatico dal computo metrico pubblicato tra i documenti di gara: controlla sempre il documento originale.</p></div>"""
    # sezione ribasso: pipeline/pag_ribasso.py (disegno approvato il 21/12/2026)
    coe = coerenza_gara(it, ac, rq)
    contesa = any(re.search(r"manodopera", x.get("titolo") or "", re.I) and re.search(r"ribass|scorpor", (x.get("titolo") or "") + (x.get("dettaglio") or ""), re.I)
                  for x in (coe or {}).get("chiarire") or [])
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import pag_ribasso as _PR
    aiuti = {"pulito": pulito, "pubblico": pubblico, "euro": euro, "ente": titolo_ente}
    blocco_st = ""
    if st and st.get("gemelle"):
        blocco_st = _PR.sezione(st, co, rq, resta(st, ac), contesa, aiuti)
    elif st:
        blocco_st = _PR.sezione_fasce(st, co, rq, resta(st, ac), contesa, aiuti, a.get("ente") or "questo ente", anni_txt())
    if not st and (co or ac or (rq or {}).get("esclusione")):
        blocco_st = ('<div class="card" id="ribasso"><h2 style="margin-top:0;color:#007aff">Concorrenza e ribasso</h2>'
                     '<p class="uff">Non ci sono abbastanza gare simili già aggiudicate per dare un ribasso di riferimento.</p>'
                     + _PR.fatti(_PR.da_sapere(resta(None, ac), _PR.soglia(None, rq)[0], criterio(it), contesa, aiuti, _PR.soglia(None, rq)[1]), _PR.chi_vince(co, aiuti)) + '</div>')
    blocco_req = blocco_partecipa(a, it, rq) if tipo == "bando" or rq or it.get("cat") else ""
    blocco_dt = blocco_date(a, it, rq)
    blocco_coe = ""
    if ac and ac.get("affidabile") is False:
        blocco_coe = (f'<div class="card" id="chiarire"><h2 style="margin-top:0;color:#007aff">Computo e progetto: i conti tornano?</h2>'
                      f'<p class="uff">I controlli automatici su totali, elenco prezzi e categorie non si fanno: la lettura del computo è da verificare '
                      f'({e(ac.get("motivo_lettura") or "")}).</p></div>')
    elif ac and (ac.get("solo_sicurezza") or not (coe and (coe["ok"] or coe["chiarire"]))):
        motivo = ("Dei documenti si legge voce per voce solo il computo della sicurezza: quello dei lavori è una scansione o in un "
                  "formato non leggibile, quindi i controlli su totali, elenco prezzi e categorie non si possono fare in automatico. "
                  "Lo ricontrolliamo ogni notte." if ac.get("solo_sicurezza") else
                  "Nei documenti scaricati non ci sono un quadro economico o un totale del bando leggibili da confrontare con il computo: "
                  "i controlli automatici non hanno trovato né conferme né differenze. La lettura di relazione e capitolato contro il computo "
                  "viene fatta a parte e compare qui appena pronta.")
        blocco_coe = (f'<div class="card" id="chiarire"><h2 style="margin-top:0;color:#007aff">Computo e progetto: i conti tornano?</h2>'
                      f'<p class="uff">{e(motivo)}</p></div>')
    if coe and (coe["ok"] or coe["chiarire"]):
        ch = coe["chiarire"]
        termine = ((rq or {}).get("chiarimenti") or {}).get("termine")
        if termine is not None and not isinstance(termine, str):          # a volte è una data, non un testo
            termine = termine.strftime("%d/%m/%Y") if hasattr(termine, "strftime") else str(termine)
        dc = "".join(
            f'<div class="dc"><b>{e(x["titolo"])}</b><p class="uff" style="margin-top:4px">{e(x["dettaglio"])}</p>'
            + "".join(f'<p class="cit"><span>{e(c.get("dove") or c.get("doc") or "")}</span>«{e(c["testo"])}»</p>' for c in x.get("citazioni") or [])
            + f'<div class="q" id="q{i}">{e(x["domanda"])}</div>'
            f'<button class="cp" type="button" onclick="navigator.clipboard.writeText(document.getElementById(\'q{i}\').innerText);'
            f'this.textContent=\'Copiata ✓\'">Copia la domanda</button></div>' for i, x in enumerate(ch))
        blocco_coe = ('<div class="card" id="chiarire"><h2 style="margin-top:0;color:#007aff">'
                      + ('I documenti dicono tutti la stessa cosa?</h2><p class="uff">Abbiamo letto i documenti di gara cercando i punti in cui '
                         'si contraddicono o non sono chiari.</p>' if coe.get("solo_documenti") else
                         'Computo e progetto: i conti tornano?</h2><p class="uff">Abbiamo confrontato il computo metrico con il bando, il quadro '
                         'economico e l\'elenco prezzi unitari'
                         + (', e letto relazione tecnica e capitolato voce per voce' if coe.get("fase2") else '') + '.</p>')
                      + (f'<h2 style="color:#c2410c">Da chiarire prima dell\'offerta ({len(ch)})</h2>'
                         f'<p class="uff">Per ogni punto c\'è la domanda già scritta da mandare all\'ente'
                         + (f', entro il <b>{e(termine)}</b>' if termine else ' entro il termine per i chiarimenti')
                         + '. Una risposta scritta vale per tutti i concorrenti e ti tutela in cantiere.</p>' + dc if ch else
                         '<p style="margin-top:12px;color:#1f9d55;font-weight:600">Nessuna differenza tra i documenti che abbiamo potuto confrontare.</p>')
                      + ('<ul class="okl">' + "".join(f'<li>{e(x)}</li>' for x in coe["ok"]) + '</ul>' if coe["ok"] else "")
                      + "".join(f'<p class="uff" style="margin-top:8px">{e(x)}</p>' for x in coe.get("info") or [])
                      + (f'<p class="f" style="text-align:left;margin-top:12px">Controllo automatico sui documenti di gara: segnaliamo solo differenze nette, mai "errori"'
                         + ('; ogni frase citata è stata ritrovata parola per parola nel documento indicato' if coe.get("fase2") else '')
                         + '. Verifica sempre sugli originali.</p></div>'))
    return f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">{ICONE}<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(titolo[:90])} · GaraPronta</title><meta name="robots" content="noindex">
<link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,400..700&display=swap" rel="stylesheet">
<style>
body{{margin:0;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#1d1d1f;background:#f5f5f7;line-height:1.55;-webkit-font-smoothing:antialiased}}
.w{{max-width:760px;margin:0 auto;padding:0 18px 50px}} header{{padding:22px 0}} header a{{font-weight:650;color:#1d1d1f;text-decoration:none}}
.card{{background:#fff;border:1px solid #e5e5ea;border-radius:26px;padding:28px 26px;margin-bottom:16px}}
.ente{{font-size:13px;color:#86868b}} h1{{font-size:28px;letter-spacing:-.03em;line-height:1.15;margin:6px 0 14px}}
.imp{{font-size:34px;font-weight:700;letter-spacing:-.03em}} .pill{{display:inline-block;background:#f0f0f3;border-radius:99px;padding:6px 12px;font-size:13px;font-weight:600;margin:10px 6px 0 0}}
.pill.b{{background:#e8f1ff;color:#007aff}} h2{{font-size:17px;margin:22px 0 6px}} p{{margin:0;font-size:15px}}
.uff{{color:#6e6e73;font-size:14px}} table{{width:100%;border-collapse:collapse}} th{{text-align:left;vertical-align:top;font-size:13px;color:#6e6e73;font-weight:500;padding:9px 12px 9px 0;width:120px;border-top:1px solid #f0f0f3}}
td{{font-size:14px;padding:9px 0;border-top:1px solid #f0f0f3}} small{{display:block;color:#86868b;font-size:11px;margin-top:2px}}
.att li{{color:#c2410c;font-size:14px;margin:4px 0}} .btn{{display:inline-block;background:#007aff;color:#fff;text-decoration:none;font-weight:600;border-radius:99px;padding:12px 22px;margin-top:8px}}
.f{{font-size:12px;color:#86868b;text-align:center}}
details summary::-webkit-details-marker{{display:none}} details[open] summary span{{display:inline-block;transform:rotate(90deg)}}
ul.okl{{list-style:none;padding:0;margin:14px 0 0}} ul.okl li{{font-size:14px;margin:7px 0;padding-left:26px;position:relative}}
ul.okl li::before{{content:"✓";position:absolute;left:0;top:0;width:18px;height:18px;border-radius:50%;background:#1f9d55;color:#fff;font-size:11px;font-weight:700;display:grid;place-items:center}}
.dc{{border:1px solid #fde2d0;background:#fff8f3;border-radius:18px;padding:16px 16px 14px;margin-top:12px}} .dc b{{color:#c2410c}}
.q{{background:#fff;border:1px solid #e5e5ea;border-radius:12px;padding:12px 14px;margin-top:10px;font-size:14px;line-height:1.5}}
.cit{{font-size:13px;color:#3a3a3c;margin-top:8px;padding-left:10px;border-left:3px solid #fdba8c}} .cit span{{display:block;font-size:11px;color:#86868b;text-transform:uppercase;letter-spacing:.03em}}
.cp{{margin-top:10px;border:0;border-radius:99px;background:#1d1d1f;color:#fff;font:600 13px Inter,sans-serif;padding:9px 16px;cursor:pointer}}
table.u th{{width:auto;font-size:11px;padding:6px 8px 6px 0}} table.u td{{font-size:12px;padding:7px 8px 7px 0;vertical-align:top}}{_PR.CSS}</style></head><body><div class="w">
<header><a href="{SITE}">{LOGO}GaraPronta</a></header>
<div class="card">
<div class="ente">{e(a.get("ente") or "")}{(" · " + e(luogo)) if luogo else ""}</div>
<h1>{e(titolo)}</h1>{badge_arrivo(it, False)}
<div class="imp">{euro(it.get("valore"))}</div>{'<p style="color:#b45309;font-size:13px">Importo ' + VERIFICA_TXT + '</p>' if "importo" in ver else ''}
<span class="pill b">{"Indagine di mercato · candidati per essere invitato" if tipo == "indagine" else "Gara aperta"}</span><span class="pill">{e(" · ".join(it.get("cat") or []) or "categoria n.d.")}</span><span class="pill">Scadenza {e(scad)}</span>
{f'<p style="color:#c2410c;font-size:14px;margin-top:14px">⏳ {e(avviso_doc)}</p>' if avviso_doc else ""}
{f'<p style="color:#b45309;font-size:14px;margin-top:14px"><b>📄 Cosa manca ·</b> {e(riga_non_pubblicati(it))}</p>' if res and riga_non_pubblicati(it) else ""}
{f'<h2>Cosa si fa</h2><p>{e(res["lavori"])}</p>' if res.get("lavori") else ""}
{blocco_lav}
<h2>Oggetto ufficiale</h2><p class="uff">{e(ufficiale)}</p>
{blocco_descr}
<div style="margin-top:22px"><a class="btn" href="{e(a.get("link") or SITE)}">Apri i documenti di gara</a>
{f'<a class="btn" style="background:#f0f0f3;color:#1d1d1f;margin-left:8px" href="{e(url_anac(a))}">Avviso ufficiale ANAC</a>' if url_anac(a) else ''}</div>
{('<p class="uff" style="margin-top:12px;color:#c2410c">Il link indicato dall\'ente non porta alla pagina della gara (o la gara non è ancora visibile sulla piattaforma). Usa l\'avviso ufficiale ANAC e, per i documenti, contatta l\'ente o riprova nei prossimi giorni: noi ricontrolliamo ogni mattina.</p>') if esito_documenti(it).startswith(("nessun file", "bloccata", "link senza")) else ''}
{('<p class="uff" style="margin-top:12px;color:#c2410c">Procedura a inviti: sulla piattaforma la scheda e i documenti sono visibili solo alle imprese invitate. Se ti interessa, chiedi all\'ente di essere invitato o iscriviti al suo elenco operatori.</p>') if esito_documenti(it).startswith("documenti riservati") else ''}
</div>
{blocco_req}
{blocco_dt}
{blocco_st}
{blocco_coe}
{blocco_comp or blocco_senza_computo(it, a)}
{blocco_partner}
{f'<div class="card"><h2 style="margin-top:0;color:#007aff">In breve · letto dai documenti di gara</h2><table>{punti}</table>' + (f'<ul class="att">{att}</ul>' if att else "") + "</div>" if punti else ""}
<div class="card"><table>
<tr><th>Ente</th><td>{e(a.get("ente") or "")}</td></tr>
<tr><th>CIG</th><td>{e(it.get("cig") or "")}</td></tr>
<tr><th>Procedura</th><td>{e(a.get("procedura") or ("Indagine di mercato" if tipo == "indagine" else "Bando"))}</td></tr>
<tr><th>Pubblicata</th><td>{e((a.get("pubblicato") or "")[:10])}</td></tr></table></div>
<p class="f">Fonte: Piattaforma di pubblicità legale ANAC (CC BY 4.0). Il riassunto è letto in automatico dai documenti: controlla sempre i documenti ufficiali prima di partecipare. · <a href="{SITE}privacy.html" style="color:#86868b">Privacy</a></p>
</div></body></html>"""


def scrivi_schede(avvisi):
    os.makedirs("g", exist_ok=True)
    n = 0
    for a in avvisi:
        if a["tipo"] != "avviso" or a["tipologia"] not in ("BANDI", "INDAGINI_DI_MERCATO_SOTTO_SOGLIA"):
            continue
        for it in a["items"]:
            if (it.get("natura") or "").lower() == "lavori" and it.get("cig"):
                tipo = "indagine" if a["tipologia"].startswith("INDAGINI") else "bando"
                try:
                    pagina = pagina_gara(a, it, tipo)
                except Exception as ex:        # mai una scheda vuota: se la pagina nuova va in errore resta quella di prima
                    print("scheda", it["cig"], "errore:", repr(ex)[:200])
                    continue
                with open(f"g/{it['cig']}.html", "w", encoding="utf-8") as f:
                    f.write(pagina)
                n += 1
    return n


_ABB = None


def _abbonati():
    """abbonati/gare.json + pipeline/abbonati.json: le gare aperte seguite per ogni abbonato e il loro stato."""
    global _ABB
    if _ABB is None:
        try:
            gare = json.load(open("abbonati/gare.json"))["gare"]
            prof = json.load(open("pipeline/abbonati.json"))["abbonati"]
        except Exception:
            gare, prof = {}, []
        _ABB = (gare, {p["email"].lower(): p["piva"] for p in prof})
    return _ABB


_C2 = None


def _chiarire(cig):
    global _C2
    if _C2 is None:
        import glob
        _C2 = {}
        for f in glob.glob("coerenza2/*/*/*.json"):
            try:
                _C2.update(json.load(open(f)))
            except Exception:
                pass
    return len((_C2.get(cig) or {}).get("chiarire") or [])


def _cosa_si_fa(cig, giorno):
    try:
        return (json.load(open(f"resoconti/{giorno}.json")).get(cig) or {}).get("lavori") or ""
    except Exception:
        return ""


def riga_stato(cig, giorno=None):
    """Una riga con quello che la scheda contiene: computo, punti da chiarire, link."""
    gare, _ = _abbonati()
    g = gare.get(cig) or {}
    pezzi = []
    if g.get("cosa_si_fa"):
        pezzi.append("📝 cosa si fa")
    if g.get("computo"):
        pezzi.append("📊 computo analizzato")
    n = _chiarire(cig)
    if n:
        pezzi.append(f'<span style="color:#c2410c">⚠️ {n} {"punto" if n == 1 else "punti"} da chiarire</span>')
    pezzi.append(f'<a href="{SITE}g/{cig}.html" style="color:{BLU};font-weight:600;text-decoration:none">Apri la scheda →</a>')
    return " · ".join(pezzi)


def _giorno_gara(it, a):
    gare, _ = _abbonati()
    if (gare.get(it.get("cig")) or {}).get("giorno"):
        return gare[it["cig"]]["giorno"]
    p = (a.get("pubblicato") or "")[:10]
    return p.replace("-", "/") if p else ""


def _breve(t, n=200):
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def sezione_ancora_aperte(u, gia):
    """Le gare aperte dell'abbonato uscite nei giorni scorsi: ogni mattina restano davanti, con scadenza e scheda."""
    gare, mappa = _abbonati()
    piva = u.get("piva_prova") or mappa.get((u.get("email") or "").lower())
    if not piva:
        return ""
    oggi = datetime.now(timezone.utc).date()
    righe = []
    for cig, g in gare.items():
        if piva not in (g.get("abbonati") or []) or cig in gia:
            continue
        sc = _scadenza(cig, g.get("giorno"))
        if sc and sc < oggi:
            continue
        righe.append((sc or date(2100, 1, 1), cig, g))
    if not righe:
        return ""
    righe.sort(key=lambda x: x[0])
    corpo = "".join(f"""<tr><td style="padding:12px 0;border-top:1px solid #f0f0f3">
<div style="font-size:12px;color:{INK3}">{html.escape(g.get('ente') or '')}{(' · ' + euro(_valore(cig, g.get('giorno')))) if _valore(cig, g.get('giorno')) else ''}{(' · <b style="color:#c2410c">' + ('scade OGGI' if sc == oggi else 'scade domani' if (sc - oggi).days == 1 else 'scade il ' + sc.strftime('%d/%m') + ' · ' + str((sc - oggi).days) + ' gg') + '</b>') if sc.year < 2100 else ''}</div>
<div style="font-size:14px;color:{INK};margin:3px 0"><a href="{SITE}g/{cig}.html" style="color:{INK};text-decoration:none">{html.escape(_titolo_lotto(cig, g))}</a></div>
<div style="font-size:12px">{riga_stato(cig) if g.get('documenti') == 'ok' else '<span style="color:' + INK3 + '">Documenti sul portale dell\'ente</span> · <a href="' + SITE + 'g/' + cig + '.html" style="color:' + BLU + ';font-weight:600;text-decoration:none">Apri la scheda →</a>'}</div></td></tr>""" for sc, cig, g in righe)
    altre = ""
    return (titolo_sezione("Le tue gare", f"Ancora aperte per te: {len(righe)}",
                           "Uscite nei giorni scorsi, in ordine di scadenza. Ogni scheda ha cosa si fa, computo e domande da fare all'ente.")
            + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:4px 22px 14px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0">{corpo}</table>{altre}</td></tr></table>')


def riassunto(u, bandi):
    """In cima all'email, in poche righe: le gare nuove per esito, quelle che scadono entro 7 giorni e i termini intermedi
    (ultime domande all'ente, sopralluogo) della settimana. Solo date lette dai dati ANAC o dai documenti."""
    from zoneinfo import ZoneInfo
    oggi = datetime.now(ZoneInfo("Europe/Rome")).date()
    quando = lambda d: "oggi" if d == oggi else "domani" if (d - oggi).days == 1 else f"{d:%d/%m}"
    blocchi = []
    cl_ = {k.replace(" ", ""): v for k, v in (PER_ISCRITTO_EXTRA.get("classi") or u.get("classi") or {}).items()}
    S = {c.replace(" ", ""): cl_.get(c.replace(" ", "")) for c in u.get("soa") or []}
    if bandi and S and "ALTRA" not in S:
        n = Counter()
        for a, it in bandi[:10]:
            rq = requisiti_gara(it)
            D = dati_verdetto(a, it, rq, categorie_partecipa(it, rq)[0])
            v = verdetto(D, S, oggi.isoformat()) if D["cats"] else ("n", "", [])
            n["da solo" if v[0] == "g" else "da solo no" if v[0] == "r" else "da controllare" if v[0] == "n" or "verificare" in v[1] or "controlla" in v[1].lower() or "SOA non" in v[1]
              else "con subappalto o partner"] += 1
        ordine = ["da solo", "con subappalto o partner", "da controllare", "da solo no"]
        if not COMPATTA:      # con le schede corte le gare nuove si leggono a colpo d'occhio: la riga non serve
            blocchi.append(("Gare nuove", [" · ".join(f"<b>{n[k]}</b> {k}" for k in ordine if n[k])]))
    gare, mappa = _abbonati()
    piva = u.get("piva_prova") or mappa.get((u.get("email") or "").lower())
    mie = [(cig, g, _scadenza(cig, g.get("giorno"))) for cig, g in gare.items() if piva and piva in (g.get("abbonati") or [])]
    riga = lambda d, cig, g, extra="": (f'<b style="color:#c2410c">{quando(d)}</b> · {extra}<a href="{SITE}g/{cig}.html" style="color:{INK};text-decoration:none">'
                                        f'{html.escape(_breve(_titolo_lotto(cig, g), 70))}</a> <span style="color:{INK3}">· {html.escape(_breve(titolo_ente(g.get("ente") or ""), 34))}</span>')
    sett = sorted((x for x in mie if x[2] and 0 <= (x[2] - oggi).days <= 7), key=lambda x: x[2])
    if sett:
        blocchi.append((f"Scadono entro 7 giorni: {len(sett)}", [riga(sc, cig, g) for cig, g, sc in sett[:3]] + ([f'<a href="{url_oggi(u)}#aperte" style="color:{BLU};font-weight:600;text-decoration:none">e altre {len(sett) - 3} ›</a>'] if len(sett) > 3 else [])))
    term = []
    for cig, g, sc in mie:
        if not sc or not 0 <= (sc - oggi).days <= 35 or g.get("documenti") != "ok" or set(campi_in_verifica(cig)) & {"date", "scadenza"}:
            continue
        rq = requisiti_gara({"cig": cig, "valore": _valore(cig, g.get("giorno"))})
        for nome, x in (("ultime domande all'ente", (rq.get("chiarimenti") or {}).get("termine")), ("sopralluogo obbligatorio", (rq.get("sopralluogo") or {}).get("obbligatorio") and (rq.get("sopralluogo") or {}).get("termine"))):
            d = x.date() if isinstance(x, datetime) else x
            if d and 0 <= (d - oggi).days <= 7 and d <= sc:
                term.append((d, riga(d, cig, g, nome + " · ")))
    if term:
        blocchi.append(("Da fare questa settimana", [x[1] for x in sorted(term, key=lambda x: x[0])[:3]]))
    if not blocchi:
        return ""
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:14px;background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:16px 22px">'
            f'<div style="font-size:12px;font-weight:700;color:{BLU}">LE TUE SCADENZE</div>'
            + "".join(f'<div style="font-size:14px;font-weight:650;color:{INK};margin-top:10px">{t}</div>' + "".join(f'<div style="font-size:13px;color:{INK};line-height:1.45;margin-top:4px">{x}</div>' for x in L) for t, L in blocchi)
            + '</td></tr></table>')


_SCAD = {}


def _scadenza(cig, giorno):
    """Scadenza della gara dal file dei dati del giorno in cui è uscita."""
    if not giorno:
        return None
    if giorno not in _SCAD:
        _SCAD[giorno] = {}
        try:
            for a in json.load(gzip.open(f"data/{giorno}.json.gz", "rt")):
                for it in a.get("items") or []:
                    s = scad_di(it, a)
                    if not it.get("cig"):
                        continue
                    try:
                        d = giorni_a(s)[0].date() if s else None      # in ora italiana
                    except Exception:
                        d = None
                    _SCAD[giorno][it["cig"]] = (d, it.get("descr") or a.get("titolo") or "", it.get("valore"))
        except Exception:
            pass
    return (_SCAD[giorno].get(cig) or (None, "", None))[0]


def _valore(cig, giorno):
    _scadenza(cig, giorno)
    return ((_SCAD.get(giorno) or {}).get(cig) or (None, "", None))[2]


def _titolo_lotto(cig, g):
    """Oggetto del singolo lotto (dai dati ANAC), completo: due lotti della stessa gara non devono sembrare uguali."""
    _scadenza(cig, g.get("giorno"))
    t = (_SCAD.get(g.get("giorno")) or {}).get(cig, (None, "", None))[1] or g.get("titolo") or ""
    return _breve(pulito(t), 160)


def titolo_sezione(eyebrow, titolo, sotto):
    return f"""<div style="margin:34px 0 14px">
<div style="font-size:13px;font-weight:600;color:{BLU};margin-bottom:4px">{eyebrow}</div>
<div style="font-size:24px;font-weight:700;letter-spacing:-.03em;color:{INK}">{titolo}</div>
<div style="font-size:14px;color:{INK2};margin-top:4px">{sotto}</div></div>"""


def tile(numero, etichetta, colore=INK, larg="50%"):
    return f"""<td width="{larg}" valign="top" style="padding:4px"><div style="background:rgba(255,255,255,.75);border-radius:18px;padding:16px 14px;border:1px solid rgba(255,255,255,.9)">
<div style="font-size:30px;font-weight:700;letter-spacing:-.04em;color:{colore};line-height:1">{numero}</div>
<div style="font-size:12px;color:{INK2};margin-top:6px;line-height:1.3">{etichetta}</div></div></td>"""


def riepilogo_diretti(diretti, u):
    if not diretti:
        return ""
    tot = sum(it.get("valore") or 0 for _, it in diretti)
    enti = Counter(a["ente"] for a, _ in diretti if a["ente"]).most_common(4)
    mx = enti[0][1] if enti else 1
    zona = "in Italia" if u["regione"].lower() in ("tutta italia", "") else f"in {u['regione']}"
    righe = "".join(f"""<tr><td style="font-size:13px;color:{INK};padding:7px 0;width:55%">{html.escape(e[:45])}</td>
<td style="padding:7px 10px"><div style="height:8px;background:#ececf0;border-radius:99px"><div style="height:8px;width:{max(10, round(n / mx * 100))}%;background:{BLU};border-radius:99px"></div></div></td>
<td align="right" style="font-size:13px;font-weight:700;color:{INK}">{n}</td></tr>""" for e, n in enti)
    return titolo_sezione("Lavori senza gara", f"{len(diretti)} affidamenti diretti {zona}",
                          f"Valore totale {euro(tot)}. Gli enti più attivi ieri:") + f"""
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:16px 22px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{righe}</table>
<div style="font-size:12px;color:{INK2};margin-top:10px;line-height:1.45">Questi enti scelgono le imprese dai loro elenchi e dalle indagini di mercato. Iscriversi agli elenchi è il primo passo per essere chiamati.</div>
</td></tr></table>"""


def riga_vincitore(a, it, con_ribasso):
    t = html.escape(pulito(a.get("titolo") or it.get("descr") or "Lavori"))
    imp = html.escape(", ".join(imprese(it))[:90])
    rb = ribasso(it) if con_ribasso else None
    destra = (f'<div style="font-size:15px;font-weight:700;color:{INK}">{euro(it.get("vincente") or it.get("valore"))}</div>'
              + (f'<div style="font-size:12px;font-weight:600;color:#1f9d55">−{str(rb).replace(".", ",")}%</div>' if rb is not None else ""))
    return f"""<tr><td style="padding:12px 0;border-top:1px solid #f0f0f3" valign="top">
<div style="font-size:12px;color:{INK3}">{html.escape((a.get('ente') or '')[:60])}{(' · ' + " ".join(it['cat'][:2])) if it.get('cat') else ''}</div>
<div style="font-size:14px;color:{INK};margin:2px 0 4px;line-height:1.3">{t}</div>
<div style="font-size:13px;font-weight:650;color:{BLU}">🏆 {imp}</div></td>
<td align="right" valign="top" style="padding:12px 0 12px 12px;border-top:1px solid #f0f0f3;white-space:nowrap">{destra}</td></tr>"""


def sezione_vincitori(titolo_e, titolo, sotto, righe, con_ribasso, nota=""):
    if not righe:
        return ""
    corpo = "".join(riga_vincitore(a, it, con_ribasso) for a, it in righe)
    return titolo_sezione(titolo_e, titolo, sotto) + f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:6px 22px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{corpo}</table>
{f'<div style="font-size:12px;color:{INK2};margin-top:8px;line-height:1.45">{nota}</div>' if nota else ''}</td></tr></table>"""


PAGINA = []          # sezioni complete della "pagina di oggi" dell'iscritto: [ancora, titolo, sotto, corpo, riga nell'email?]
_TESTA = re.compile(r'^\s*<div style="margin:34px 0 14px">\s*<div[^>]*>(.*?)</div>\s*<div[^>]*>(.*?)</div>\s*<div[^>]*>(.*?)</div>\s*</div>', re.S)


def apribile(ancora, blocco, in_email=True):
    """Una sezione lunga non sta più nell'email: lì resta una riga con la freccia, il contenuto intero va nella pagina di oggi.
    (Nelle email una finestra che si apre sul posto non funziona in tutti i programmi di posta: la freccia apre la pagina, già su quella sezione.)"""
    m = _TESTA.match(blocco or "")
    if not m:
        return
    senza = lambda x: html.unescape(re.sub(r"<[^>]+>", "", x)).strip()
    sotto = re.split(r"(?<=[.!?])\s", senza(m.group(3)))[0]
    PAGINA.append([ancora, senza(m.group(2)), _breve(sotto, 110), blocco[m.end():], in_email])


def token_oggi(u):
    import hashlib
    return hashlib.sha256(("oggi|" + (u.get("email") or "").lower()).encode()).hexdigest()[:16]


def url_oggi(u):
    return f"{SITE}g/oggi/{token_oggi(u)}.html"


def righe_apribili(u):
    R = [x for x in PAGINA if x[4]]
    if not R:
        return ""
    base = url_oggi(u)
    bordo = lambda i: "border-top:1px solid #f0f0f3" if i else ""
    righe = "".join(f"""<tr><td style="padding:15px 0;{bordo(i)}"><a href="{base}#{a}" style="text-decoration:none;color:{INK}">
<span style="display:block;font-size:16px;font-weight:650;color:{INK};line-height:1.3">{html.escape(t)}</span>
<span style="display:block;font-size:13px;color:{INK2};line-height:1.4;margin-top:2px">{html.escape(s)}</span></a></td>
<td width="44" align="right" valign="middle" style="padding:15px 0;{bordo(i)}"><a href="{base}#{a}" style="display:inline-block;width:34px;height:34px;line-height:32px;border-radius:17px;background:#e8f1ff;color:{BLU};font-size:22px;font-weight:600;text-align:center;text-decoration:none">›</a></td></tr>""" for i, (a, t, s, _, _) in enumerate(R))
    return (titolo_sezione("Tocca la freccia per aprire", "Il resto di oggi", "") +
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:4px 22px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0">{righe}</table></td></tr></table>')


def con_soa(u, corpo):
    """Le schede aperte dall'email o dalla pagina mostrano il semaforo "puoi partecipare" con le SOA dell'impresa."""
    sp = ",".join(c.replace(" ", "") + (("-" + u["classi"][c]) if (u.get("classi") or {}).get(c) else "") for c in u.get("soa") or [] if c != "ALTRA")
    return re.sub(r'(' + re.escape(SITE) + r'g/[A-Z0-9]+\.html)(?=[#"])', lambda m: m.group(1) + "?soa=" + urllib.parse.quote(sp), corpo) if sp else corpo


def scrivi_pagina_oggi(u, giorno):
    """La pagina di oggi dell'iscritto: le sezioni che nell'email sono una riga, ognuna in un riquadro che si apre con la freccia.
    Non contiene nome, email o partita IVA: solo dati pubblici scelti per le sue categorie e la sua zona."""
    if not PAGINA:
        return None
    gg = datetime.strptime(giorno, "%d/%m/%Y") + timedelta(days=1)
    mesi = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]
    sez = "".join(f'<details id="{a}"><summary><span><b>{html.escape(t)}</b><small>{html.escape(s)}</small></span></summary><div class="c">{corpo}</div></details>' for a, t, s, corpo, _ in PAGINA)
    pag = f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">{ICONE}<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta name="color-scheme" content="light"><title>Il resto di oggi · GaraPronta</title>
<style>body{{margin:0;background:#f5f5f7;font-family:{FONT};color:{INK};overflow-wrap:anywhere;-webkit-font-smoothing:antialiased}}.w{{max-width:600px;margin:0 auto;padding:18px 12px 70px}}
.t{{display:flex;justify-content:space-between;align-items:center;font-size:16px;font-weight:650}}.t a{{color:{INK};text-decoration:none}}.t span{{font-size:12px;color:{INK2};font-weight:400}}
h1{{font-size:32px;letter-spacing:-.04em;line-height:1.08;margin:26px 0 6px}}p.s{{color:{INK2};font-size:14px;margin:0 0 18px}}
details{{margin-top:12px;scroll-margin-top:12px}}summary{{list-style:none;cursor:pointer;background:#fff;border:1px solid #ececf0;border-radius:22px;padding:16px 20px;display:flex;align-items:center;gap:14px}}
summary::-webkit-details-marker{{display:none}}summary b{{display:block;font-size:17px;font-weight:650;line-height:1.3}}summary small{{display:block;color:{INK2};font-size:13px;line-height:1.4;margin-top:2px}}
summary::after{{content:"›";flex:none;margin-left:auto;width:34px;height:34px;line-height:31px;border-radius:17px;background:#e8f1ff;color:{BLU};font-size:22px;font-weight:600;text-align:center;transition:transform .2s}}
details[open]>summary::after{{transform:rotate(90deg)}}summary:focus-visible{{outline:3px solid #9cccff;outline-offset:2px}}.c{{margin-top:10px}}
@media (prefers-reduced-motion:reduce){{summary::after{{transition:none}}}}</style></head><body><div class="w">
<div class="t"><a href="{SITE}">{LOGO}GaraPronta</a><span>{gg.day} {mesi[gg.month - 1]}</span></div>
<h1>Il resto di oggi</h1><p class="s">Tocca una freccia per aprire. Le gare nuove sono nell'email di stamattina.</p>
{sez}
<p class="s" style="margin-top:26px;font-size:12px;text-align:center">Fonte: Piattaforma di pubblicità legale ANAC (dati CC BY 4.0). Controlla sempre i requisiti sui documenti ufficiali.</p></div>
<script>function apri(){{var d=document.getElementById(location.hash.slice(1));if(d&&d.tagName==="DETAILS"){{d.open=true;d.scrollIntoView()}}}}apri();addEventListener("hashchange",apri);</script></body></html>"""
    os.makedirs("g/oggi", exist_ok=True)
    f = f"g/oggi/{token_oggi(u)}.html"
    open(f, "w").write(con_soa(u, pag))
    return f


def email_html(u, bandi, indagini, elenchi, diretti, giorno):
    """L'email intera; se supera il tetto di Gmail si accorcia un passo alla volta finché ci sta. Esito, importo, scadenza e link restano sempre."""
    quante = min(len(indagini), 8) + min(len(bandi), 10)
    for livello, mini in [(0, 0), (1, 0), (2, 0), (3, 0)] + [(3, k) for k in range(quante - 1, 0, -1)] + [(3, -1), (4, -1)]:      # dal livello 3 anche gli elenchi in fondo si accorciano
        CORTA.update(livello=livello, mini=mini, n=0)
        corpo, n = _email_html(u, bandi, indagini, elenchi, diretti, giorno)
        if len(corpo.encode()) <= TETTO_EMAIL:
            break
    CORTA.update(livello=0, mini=0, n=0)
    try:
        scrivi_pagina_oggi(u, giorno)
    except Exception as ex:
        print("  pagina di oggi non scritta:", repr(ex)[:200])
    return corpo, n


def _email_html(u, bandi, indagini, elenchi, diretti, giorno):
    soa = set(u["soa"])
    n = len(bandi) + len(indagini)
    profilo = f'{" · ".join(u["soa"]) or "Tutte le categorie"} · {u["regione"]}'
    gg = datetime.strptime(giorno, "%d/%m/%Y")
    mesi = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]
    data_txt = f"{gg.day} {mesi[gg.month - 1]}"
    head = f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-radius:28px;background:#dbe9ff;background-image:linear-gradient(135deg,#cfe6ff 0%,#eef3ff 45%,#f3ecff 100%)">
<tr><td style="padding:26px 24px 20px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td style="font-size:16px;font-weight:650;color:{INK}">{LOGO_EMAIL}GaraPronta</td>
<td align="right" style="font-size:12px;color:{INK2}">{data_txt}</td></tr></table>
<div style="font-size:40px;font-weight:700;letter-spacing:-.045em;line-height:1.02;color:{INK};margin:26px 0 8px">{n} {"occasione" if n == 1 else "occasioni"}<br><span style="color:{INK3}">per te oggi.</span></div>
<div style="font-size:13px;color:{INK2};margin-bottom:18px">{html.escape(profilo)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
{(tile(len(indagini), "invito a cui candidarti" if len(indagini) == 1 else "inviti a cui candidarti", BLU) + tile(len(bandi), "gara nuova per te" if len(bandi) == 1 else "gare nuove per te")) if indagini and bandi else ""}
</tr></table></td></tr></table>"""
    blocchi = [head]
    PAGINA.clear()
    if indagini:
        blocchi.append(titolo_sezione("Fatti invitare", "Cercano imprese come la tua",
                                      "Candidati entro la scadenza per essere invitato alla gara.") +
                       "".join(scheda(a, it, soa, "indagine") for a, it in indagini[:8]))
    if bandi:
        blocchi.append(titolo_sezione("Gare aperte", "Le gare per le tue categorie",
                                      "Ordinate per importo. Il verde vuol dire che hai già tutto.") +
                       "".join(scheda(a, it, soa, "bando") for a, it in bandi[:10]))
    try:   # scadenze della settimana: dopo le gare nuove, che sono il motivo dell'email
        blocchi.append(riassunto(u, bandi))
    except Exception as ex:
        print("  riassunto non inserito:", repr(ex)[:200])
    try:   # gare uscite in Gazzetta europea e non ancora su ANAC
        import europa as _EU
        blocchi.append(_EU.blocco(u, giorno))
    except Exception as ex:
        print("  Gazzetta europea non inserita:", repr(ex)[:200])
    try:   # avvisi piccoli ed elenchi letti sui siti e sulle piattaforme degli enti
        import enti_avvisi as _EA
        if len(_EA.per_utente(u)) > 3:
            apribile("avvisi", _EA.blocco(u, 40), False)
        blocchi.append(re.sub(r">e altri (\d+)\.</div>", lambda m: f'><a href="{url_oggi(u)}#avvisi" style="color:{BLU};font-size:13px;font-weight:600;text-decoration:none">e altri {m.group(1)} ›</a></div>', _EA.blocco(u, 3)))
        blocchi.append(_EA.blocco_albi(u))
    except Exception as ex:
        print("  avvisi degli enti non inseriti:", repr(ex)[:200])
    if elenchi:
        blocchi.append(titolo_sezione("Elenchi aperti", "Iscriviti e fatti chiamare", "Enti che stanno raccogliendo le imprese da invitare.") +
                       "".join(f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 12px;background:#fff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:18px 22px">
<div style="font-size:15px;font-weight:650;color:{INK}">{html.escape(a['ente'][:70])}</div>
<div style="font-size:13px;color:{INK2};margin:4px 0 12px">{html.escape(pulito(a['titolo'] or it['descr']))}</div>
<a href="{html.escape(a.get('link') or SITE)}" style="color:{BLU};font-size:14px;font-weight:600;text-decoration:none">Come iscriversi →</a></td></tr></table>""" for a, it in elenchi))
    cerc = PER_ISCRITTO_EXTRA.get("cercano") or []
    if cerc:
        righe_c = "".join(f"""<tr><td style="padding:12px 0;border-top:1px solid #f0f0f3">
<div style="font-size:12px;color:{INK3}">{html.escape(a.get('ente') or '')} · {html.escape(regione(it) or '')}</div>
<div style="font-size:14px;color:{INK};margin:3px 0"><a href="{html.escape(url_scheda(it))}" style="color:{INK};text-decoration:none">{html.escape(pulito(a.get('titolo') or it.get('descr') or ''))}</a></div>
{('<div style="font-size:13px;color:' + INK2 + ';margin:4px 0">' + html.escape(_breve(_cosa_si_fa(it.get('cig'), _giorno_gara(it, a)))) + '</div>') if _cosa_si_fa(it.get('cig'), _giorno_gara(it, a)) else ''}
<div style="font-size:12px;color:{INK2}">{euro(it.get('valore'))} · prevalente <b>{html.escape((prevalente(it) or '').replace(' ', ''))}</b> · serve anche <b style="color:{BLU}">{html.escape(', '.join(c.replace(' ', '') for c in it['cat'] if c in set(u['soa'])))}</b></div>
<div style="font-size:12px;margin-top:6px">{riga_stato(it.get('cig'))}</div></td></tr>""" for a, it in cerc)
        blocchi.append(titolo_sezione("Cercano proprio te", "Gare dove serve la tua specializzazione",
                                      "La tua categoria è richiesta come secondaria: le imprese che partecipano devono avere un partner come te (raggruppamento o subappalto qualificato).") +
                       f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:4px 22px 14px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0">{righe_c}</table></td></tr></table>')
    gia = {it.get("cig") for _, it in bandi + indagini + cerc}
    # 30/12/2026: queste sezioni nell'email sono una riga con la freccia; il contenuto intero è nella pagina di oggi
    apribile("aperte", sezione_ancora_aperte(u, gia))
    apribile("enti", sezione_miei_enti(PER_ISCRITTO_EXTRA.get("mov") or []))
    esiti = PER_ISCRITTO_EXTRA.get("esiti") or []
    if esiti:
        rbs = [ribasso(it) for _, it in esiti if ribasso(it) is not None]
        med = sorted(rbs)[len(rbs) // 2] if rbs else None
        apribile("esiti", sezione_vincitori(
            "Esiti di gara", "Chi ha vinto ieri",
            f"{len(esiti)} gare aggiudicate nelle tue categorie" + (f" · ribasso mediano {str(med).replace('.', ',')}%" if med is not None else ""),
            esiti[:40], True, "Importo di aggiudicazione e ribasso rispetto alla base d'asta, dai dati ANAC."))
    try:   # gare a inviti partite (piattaforme degli enti) ogni giorno; lavori nei programmi triennali il lunedì
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import inviti as _INV
        apribile("inviti", _INV.blocco_email_inviti(u, INK, INK2, INK3, BLU, 20))
        if datetime.now(timezone.utc).weekday() == 0 or os.environ.get("ARRIVO") == "1":
            apribile("programmi", _INV.blocco_email_programmi(u, INK, INK2, INK3, BLU))
    except Exception as ex:
        print("  gare a inviti / programmi non inseriti:", ex)
    if datetime.now(timezone.utc).weekday() == 0 or os.environ.get("MAPPA") == "1":
        apribile("mappa", sezione_enti(u))
    if datetime.now(timezone.utc).weekday() == 0 or os.environ.get("ARRIVO") == "1":
        try:
            apribile("arrivo", _arrivo().blocco_email(u, INK, INK2, INK3, BLU))
        except Exception as ex:
            print("  lavori in arrivo non inseriti:", ex)
    # i lavori affidati senza gara non stanno più nell'email (Pierfranco, 30/12/2026): restano in fondo alla pagina di oggi
    apribile("diretti", riepilogo_diretti(diretti, u), False)
    top = PER_ISCRITTO_EXTRA.get("diretti_top") or []
    if top:
        apribile("affidati", sezione_vincitori(
            "Affidamenti diretti", "A chi sono andati i lavori",
            "I più rilevanti per te, con l'impresa scelta dall'ente.", top[:20], False,
            "Sotto i 150.000 € l'ente sceglie l'impresa e deve ruotare gli inviti: chi è iscritto ai suoi elenchi ha più occasioni di essere chiamato."), False)
    blocchi.append(righe_apribili(u))
    if not (indagini or bandi or elenchi):
        blocchi.insert(1, f'<div style="background:#fff;border-radius:22px;border:1px solid #ececf0;padding:18px 22px;margin-top:20px;font-size:14px;color:{INK}">Ieri nessuna gara nuova per le tue categorie nella tua zona. Ti scriviamo appena esce.</div>')
    if CORTA["livello"] >= 4:           # ultima risorsa: le sezioni in fondo restano sul sito
        blocchi, tolte = [x for x in blocchi if x], 0
        while len(blocchi) > 5 and sum(len(x.encode()) for x in blocchi) > TETTO_EMAIL - 7000:
            blocchi.pop(); tolte += 1
        if tolte:
            blocchi.append(f'<div style="font-size:13px;color:{INK2};margin-top:24px;text-align:center">Oggi le occasioni sono tante: <a href="{url_oggi(u)}" style="color:{BLU}">il resto è nella pagina di oggi</a>.</div>')
    corpo = f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"></head>
<body style="margin:0;padding:0;background:#f5f5f7;font-family:{FONT};color:{INK};overflow-wrap:anywhere;word-break:break-word;-webkit-font-smoothing:antialiased">
<div style="display:none;max-height:0;overflow:hidden">{len(indagini)} {"invito" if len(indagini) == 1 else "inviti"} e {len(bandi)} {"gara nuova" if len(bandi) == 1 else "gare nuove"} nella tua zona.</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f5f5f7"><tr><td align="center" style="padding:20px 12px 40px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px"><tr><td>
{''.join(blocchi)}
<div style="text-align:center;margin:34px 0 0">
<table role="presentation" cellpadding="0" cellspacing="0" align="center"><tr><td style="background:{INK};border-radius:999px"><a href="{SITE}" style="display:inline-block;padding:12px 22px;color:#fff;font-size:14px;font-weight:600;text-decoration:none">Modifica categorie e zona</a></td></tr></table></div>
<div style="font-size:11px;color:{INK3};margin-top:26px;line-height:1.55;text-align:center">Fonte: Piattaforma di pubblicità legale ANAC (dati CC BY 4.0). Controlla sempre i requisiti sui documenti ufficiali.<br>
Ribassi: mediana delle gare vinte {anni_txt()}, dalla Banca dati nazionale dei contratti pubblici (ANAC, CC BY-SA 4.0). È un dato di mercato, non un consiglio d'offerta.<br>
Ricevi questa email perché ti sei iscritto a GaraPronta · <a href="mailto:garapronta@gmail.com?subject=Disiscrivimi" style="color:{INK3}">Disiscriviti</a> · <a href="{SITE}privacy.html" style="color:{INK3}">Privacy</a></div>
</td></tr></table></td></tr></table></body></html>"""
    corpo = con_soa(u, corpo)
    return corpo, n


def invia(key, to, oggetto, corpo):
    return http_json(f"{BREVO}/smtp/email", headers={"api-key": key}, method="POST", data={
        "sender": SENDER, "to": [{"email": to}], "subject": oggetto, "htmlContent": corpo,
        "tags": ["garapronta-giornaliera"]})


# ---------------------------------------------------------------- main

def giorno_default():
    """Di sera (dalle 18 ora italiana) il giorno stesso, per il giro serale; altrimenti ieri."""
    from zoneinfo import ZoneInfo
    ora = datetime.now(ZoneInfo("Europe/Rome"))
    return (ora if ora.hour >= 18 else ora - timedelta(days=1)).strftime("%d/%m/%Y")


PROBLEMI_EMAIL = []


def main():
    global RESOCONTI
    giorno = os.environ.get("DATA") or giorno_default()
    modo = os.environ.get("MODE", "tutto")
    print(f"== Giorno {giorno} · modo {modo}")
    if modo == "arrivo":
        print(f"Pagine dei lavori in arrivo: {_arrivo().scrivi_pagine()}")
        return
    dd = datetime.strptime(giorno, "%d/%m/%Y")
    if modo in ("invio", "schede") and os.path.exists(f"data/{dd:%Y/%m/%d}.json.gz"):
        avvisi = json.load(gzip.open(f"data/{dd:%Y/%m/%d}.json.gz", "rt"))
        print(f"Letti {len(avvisi)} avvisi salvati")
    else:
        grezzi = scarica(giorno)
        avvisi = [estrai(a) for a in grezzi]
        path = salva(giorno, avvisi)
        print(f"Scaricati {len(grezzi)} avvisi, salvati in {path}")
    if modo == "dati":
        return
    if modo == "schede":
        dd2 = datetime.strptime(giorno, "%d/%m/%Y")
        rp = f"resoconti/{dd2:%Y/%m/%d}.json"
        RESOCONTI = json.load(open(rp)) if os.path.exists(rp) else {}
        print(f"Schede web scritte: {scrivi_schede(avvisi)}")
        key = os.environ.get("BREVO_API_KEY")
        if key:
            print(f"Mappe enti scritte: {scrivi_mappe(iscritti(key, os.environ.get('BREVO_LIST_ID', '5')))}")
        return
    rp = f"resoconti/{dd:%Y/%m/%d}.json"
    RESOCONTI = json.load(open(rp)) if os.path.exists(rp) else {}
    for g in (os.environ.get("ANCHE_GIORNI") or "").split() if modo == "invio" else []:      # giorni la cui email non è partita: le loro gare entrano in questa
        g2 = datetime.strptime(g, "%d/%m/%Y")
        if g == giorno or not os.path.exists(f"data/{g2:%Y/%m/%d}.json.gz"):
            continue
        altri = json.load(gzip.open(f"data/{g2:%Y/%m/%d}.json.gz", "rt"))
        gia_cig = {it.get("cig") for a in avvisi for it in a.get("items") or [] if it.get("cig")}
        altri = [a for a in altri if not any(it.get("cig") in gia_cig for it in a.get("items") or [])]
        avvisi += altri
        r2 = f"resoconti/{g2:%Y/%m/%d}.json"
        RESOCONTI = {**(json.load(open(r2)) if os.path.exists(r2) else {}), **RESOCONTI}
        print(f"Aggiunti {len(altri)} avvisi del {g}: quel giorno l'email non era partita")
    print(f"Resoconti disponibili: {len(RESOCONTI)}")
    print("Per tipologia:", dict(Counter(a["tipologia"] for a in avvisi if a["tipo"] == "avviso").most_common()))

    key = os.environ.get("BREVO_API_KEY")
    if not key:
        print("Nessuna BREVO_API_KEY: mi fermo dopo il salvataggio.")
        return
    print(f"Clic su Segui/Non seguire elaborati: {aggiorna_seguiti(key)}")
    utenti = iscritti(key, os.environ.get("BREVO_LIST_ID", "5"))
    live, dry = os.environ.get("LIVE") == "1", os.environ.get("DRY") == "1"
    print(f"Iscritti: {len(utenti)} · modalità {'LIVE' if live else 'PROVA (solo +test)'}{' · DRY' if dry else ''}")
    if not live:
        # PROVA (Pierfranco, 4/12/2026): l'indirizzo +test riceve ESATTAMENTE la mail dell'abbonato di prova (Codimar:
        # solo Lazio e Abruzzo, le sue SOA e classifiche), non quella del suo profilo Brevo (che è "Tutta Italia").
        try:
            prova = json.load(open("pipeline/abbonati.json"))["abbonati"][0]
            soa_p, classi_p = leggi_soa(prova.get("soa") or "")
            for u in utenti:
                if "+test" in u["email"]:
                    u.update({"soa": soa_p, "classi": classi_p, "regione": prova.get("regione") or "",
                              "settore": "Lavori edili", "nome_prova": prova.get("nome"), "piva_prova": prova.get("piva")})
                    print(f"  {u['email']}: profilo dell'abbonato di prova {prova.get('nome')} ({u['regione']})")
        except Exception as e:
            print(f"  profilo dell'abbonato di prova non letto: {e!r}")
    os.makedirs("anteprime", exist_ok=True)
    inviate = 0
    import settori as _S
    attesa = [u for u in utenti if u["settore"] != "Lavori edili" and u["settore"] not in _S.ATTIVI]
    if attesa:
        print(f"In lista d'attesa (settori non ancora attivi): {len(attesa)} · " +
              ", ".join(f"{k}: {v}" for k, v in Counter(u['settore'] for u in attesa).most_common()))
    aperte_settori = None
    for u in [u for u in utenti if u["settore"] == "Lavori edili" or u["settore"] in _S.ATTIVI]:
        if u["settore"] in _S.ATTIVI:           # impianti e manutenzioni, servizi tecnici: pipeline/pag_settori.py
            sys.path.insert(0, "tools")
            import pag_settori as _P, settori_aperte as _A
            aperte_settori = aperte_settori or _A.aperte()
            sel = _P.scegli(avvisi, u)
            corpo, n = _P.email(u, sel, _A.per_utente(aperte_settori, u), giorno)
            b, i, e, d = sel["bandi"], sel["indagini"], sel["elenchi"], sel["diretti"]
        else:
            b, i, e, d = per_iscritto(avvisi, u)
            corpo, n = email_html(u, b, i, e, d, giorno)
        try:                              # rilettura dell'email finita, prima di spedirla
            sys.path.insert(0, "tools")
            from controllo_finale import controlla_email
            pb = controlla_email(corpo)
            if pb:
                PROBLEMI_EMAIL.extend(f"{u.get('nome_prova') or u['email']}: {x}" for x in pb)
                print("  ATTENZIONE email:", "; ".join(pb))
        except Exception as ex:
            print("  controllo dell'email non riuscito:", repr(ex)[:200])
        nome = u["email"].replace("@", "_at_")
        with open(f"anteprime/{nome}.html", "w") as f:
            f.write(corpo)
        print(f"  {u['email']}: {len(b)} bandi, {len(i)} indagini, {len(e)} elenchi, {len(d)} affid. diretti")
        if dry or (not live and "+test" not in u["email"]):
            continue
        oggetto = f"{n} {'occasione' if n == 1 else 'occasioni'} per te oggi · {(u['settore'] if u['settore'] in _S.ATTIVI else ' '.join(u['soa'][:3])) or 'GaraPronta'}" if n else "GaraPronta · il punto di oggi"
        invia(key, u["email"], oggetto, corpo)
        inviate += 1
    print(f"Email inviate: {inviate}")
    json.dump({"giorno": datetime.now().strftime("%Y-%m-%d"), "problemi": PROBLEMI_EMAIL}, open("abbonati/controllo_email.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
