"""Profilo dei professionisti (settore "Servizi tecnici"): professione e provincia, chi può partecipare a una gara, incarichi vicini adatti.

All'iscrizione professione e provincia viaggiano nel campo SOA, che per i tecnici è vuoto: "PROF=Geometra; PROV=L'Aquila".
"chi può": se la gara è stata letta per intero decide la scheda (campo chi_puo, dai requisiti scritti nei documenti);
se no è una stima da titolo e importo, e nell'email c'è scritto che è una stima.
"""
import functools, glob, gzip, json, os, re, unicodedata
from datetime import date, timedelta
import garapronta as g, settori as S

PROFESSIONI = ("Geometra", "Ingegnere", "Architetto", "Geologo", "Perito industriale", "Studio o società")
_QUI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
_R = lambda s: re.compile(s, re.I)


def leggi_profilo(testo):
    """'PROF=Geometra; PROV=L'Aquila' -> {'professione': 'Geometra', 'provincia': "L'Aquila"}"""
    d = dict(x.strip().split("=", 1) for x in re.split(r";", testo or "") if "=" in x)
    p = d.get("PROF", "").strip()
    return {"professione": p if p in PROFESSIONI else "", "provincia": d.get("PROV", "").strip()[:40]}


def _k(t):
    return re.sub(r"[^A-Z]", "", unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper())


_ALIAS = {"REGGIOEMILIA": "REGGIONELLEMILIA", "MONZAEBRIANZA": "MONZAEDELLABRIANZA", "BOLZANOBOZEN": "BOLZANO", "VALLEDAOSTAVALLEEDAOSTE": "AOSTA", "OLBIATEMPIO": "SASSARI"}


def _kp(t):
    """Nome della provincia, uguale nelle varie fonti."""
    return _ALIAS.get(_k(t), _k(t))


@functools.lru_cache(None)
def _province():
    """comune -> provincia (solo se il nome è di una provincia sola) e codice fiscale dell'ente -> provincia."""
    da = {}
    for n in json.load(open(f"{_QUI}/indici/comuni_coord.json"))["nomi"]:
        if "|" in n:
            c, p = n.split("|")
            da.setdefault(_k(c), set()).add(_kp(p))
    enti = {x["cf"]: _kp(x.get("prov")) for x in json.load(gzip.open(f"{_QUI}/indici/enti.json.gz", "rt")).values() if x.get("cf") and x.get("prov")}
    return {c: next(iter(p)) for c, p in da.items() if len(p) == 1}, enti


def provincia(a, it):
    """Provincia del luogo del lavoro; se il luogo non dice niente, quella dell'ente (non per gli enti nazionali)."""
    com, enti = _province()
    p = com.get(_k(it.get("istat")))
    if p:
        return p
    if re.search(r"\banas\b|consip|ministero|comando|agenzia del demanio|invitalia|rete ferroviaria", a.get("ente") or "", re.I):
        return ""
    return enti.get(a.get("cf_ente") or "", "")


# ---------------------------------------------------------------- chi può partecipare
_GEOL = _R(r"geolog|geotecn|geofisic|sondagg|carotagg|indagini (?:geo|sismic)")
_STRUTT = _R(r"sismic|struttur|cemento armato|\bc\.?a\.?\b|ponte\b|ponti\b|viadott|galleri|collaudo statico|vulnerabilit|ospedal|demolizione e ricostruzione")
_IMP = _R(r"impiant|antincendi|prevenzione incendi|elettric|fotovolt|termic")
_IDRO = _R(r"idrogeolog|idraulic|frana|frane|dissest|versant|fiume|torrent|argin|difesa del suolo|bonifica")
_VINC = _R(r"restauro|vincolat|beni culturali|palazzo ducale|chiesa|castello")
_NO = _R(r"archeolog|legale|avvocat|agronom|forestal|taglio|martellata|musical|software|piattaforma informatic|personale ferrovi|igiene urbana|rifiuti|notaril|tribut|contributiv|"
         r"biglietti|workshop|assicurat|psicolog|sanitari|medic|marsicaland|progettazione (?:social|europe|cultural)|direttore artistic|laboratorio|prove (?:di laboratorio|sui materiali)")
_GEOM = _R(r"sicurezza|\bCS[EP]\b|catast|accatast|frazionament|riliev|topograf|plano.?altimetr|stim[ae]\b|perizi|contabil|misura|direttore operativo|ispettore|direzione (?:dei )?lavori|\bD\.?L\.?\b|"
           r"attestat\w+ (?:di )?prestazione|\bA\.?P\.?E\.?\b|strad[ae]|viabilit|marciapied|cimiter|manutenzion|asfalt|supporto al r\.?u\.?p|progettazione|p\.?f\.?t\.?e|collaudo (?:tecnico.)?amministrativ|regolare esecuzione")


def adatto(prof, titolo, valore):
    """Un incarico piccolo può interessare a questa professione? (dal titolo: serve a scegliere cosa mostrare, non a dire che si può vincere)"""
    t = titolo or ""
    if _NO.search(t):
        return False
    if prof == "Geologo":
        return bool(_GEOL.search(t))
    if _GEOL.search(t) and not re.search(r"direzione (?:dei )?lavori|progett|sicurezza", t, re.I):
        return False
    if prof == "Geometra":
        return (bool(_GEOM.search(t)) and not _STRUTT.search(t) and not _IDRO.search(t) and not _GEOL.search(t) and (valore or 0) < 40_000
                and not re.search(r"verifica (?:del(?:la|le) |di |informale )?progett|paratia|acustic|antincendi|impiant|restauro|vincolat|demolizion|palestr|chiesa|convent|restaur|multimedial|museo|\bCED\b", t, re.I))
    if prof == "Perito industriale":
        return bool(_IMP.search(t) or re.search(r"sicurezza|\bCS[EP]\b", t, re.I))
    return True


def chi_puo(prof, a, it, res=None):
    """(esito, perché, certo) · esito: 'solo' | 'squadra' | 'no' | ''. certo = preso dai requisiti scritti nei documenti."""
    if not prof:
        return "", "", False
    x = ((res or {}).get("chi_puo") or {}).get(prof)
    if isinstance(x, dict) and x.get("esito") in ("solo", "squadra", "no") and x.get("perche"):
        return x["esito"], x["perche"], True
    if prof == "Studio o società" or (res or {}).get("lavori"):
        return "", "", False
    t, v, sp = f'{a.get("titolo") or ""} {it.get("descr") or ""}', it.get("valore") or 0, set(S.di(a, it)[1] if S.di(a, it) else [])
    geol = "Geologia, indagini e rilievi" in sp and bool(_GEOL.search(t))
    perche = []
    if geol and prof != "Geologo" and len(sp) > 1:
        perche.append("c'è anche la parte geologica")
    if prof == "Geologo" and len(sp) > 1:
        perche.append("chiede anche progetto o direzione lavori")
    if prof == "Geometra" and (_STRUTT.search(t) or _IDRO.search(t)):
        perche.append("opere strutturali o idrauliche, da ingegnere" if not _VINC.search(t) else "opere strutturali o vincolate")
    if v >= 140_000:
        perche.append(f"vale {g.euro(v)}: di solito servono lavori simili già svolti e più figure")
    return ("squadra", "; ".join(perche), False) if perche else ("", "", False)


NOMI = {"solo": ("Puoi farla da solo", "#1f7a3f", "#e5f6ea"), "squadra": ("Serve una squadra", "#9a5b00", "#fff3df"), "no": ("Non adatta alla tua professione", "#6e6e73", "#f0f0f3")}


def riga_chi(prof, a, it, res=None):
    """La frase per l'email: esito e perché. Vuota se non c'è niente di sicuro da dire."""
    es, perche, certo = chi_puo(prof, a, it, res)
    if not es:
        return ""
    n, col, sf = NOMI[es]
    n = n if certo else "Di solito serve una squadra"
    return (f'<div style="font-size:13px;line-height:1.45;color:{col};background:{sf};border-radius:12px;padding:10px 12px;margin-top:10px"><b>{prof}: {n[0].lower() + n[1:]}</b> · {g.html.escape(perche)}.'.replace("..", ".") +
            ("" if certo else ' <span style="opacity:.75">(stima da titolo e importo: documenti non ancora letti)</span>') + "</div>")


# ---------------------------------------------------------------- incarichi dati senza gara, vicini e adatti
@functools.lru_cache(None)
def _diretti(da):
    out, visti = [], set()
    for f in sorted(glob.glob("data/20*/*/*.json.gz"), reverse=True):
        if f[5:15] < da:
            break
        for a in json.load(gzip.open(f, "rt")):
            if a.get("tipo") != "avviso" or not (a.get("tipologia") or "").startswith("AFFIDAMENTI_DIR"):
                continue
            for it in a.get("items") or []:
                if it.get("cig") in visti or not it.get("aggiudicatari") or not it.get("valore"):
                    continue
                d = S.di(a, it)
                if d and d[0] == S.TECNICI:
                    visti.add(it.get("cig"))
                    out.append((f[5:15], a, it, d[1]))
    return out


def vicini(u, giorni=120):
    """Incarichi adatti alla professione, nella provincia (o nelle regioni) dell'iscritto: (righe recenti, enti che ne danno di più, dove)."""
    prof, prov, regs = u.get("professione") or "", _kp(u.get("provincia")), set(g.regioni_di(u))
    import pag_settori as P
    L = [x for x in _diretti((date.today() - timedelta(days=giorni)).strftime("%Y/%m/%d"))
         if (provincia(x[1], x[2]) == prov if prov else (not regs or regs & set(S.regioni_di(x[1], x[2])))) and adatto(prof, P.titolo_di(x[1], x[2]), x[2]["valore"]) and x[2]["valore"] < 140_000]
    soli, enti = {}, {}
    for x in L:      # stesso incarico pubblicato due volte: una riga
        soli.setdefault((_k(x[1].get("ente")), P.titolo_di(x[1], x[2])[:120], x[2]["valore"]), x)
    L = list(soli.values())
    for gi, a, it, sp in L:
        enti.setdefault(_k(a.get("ente")), []).append((gi, a, it))
    return L, sorted(enti.values(), key=lambda v: (-len(v), v[0][0])), giorni


@functools.lru_cache(None)
def _siti():
    return json.load(gzip.open(f"{_QUI}/indici/ipa_siti.json.gz", "rt"))


def sito(a):
    return _siti().get(a.get("cf_ente") or "") or ""
