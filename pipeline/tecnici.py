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


# ================================================================ scheda completa per gli studi (come "Puoi partecipare", ribassi e partner delle gare di lavori)
def _num(t):
    return [float(x.replace(".", "").replace(",", ".")) for x in re.findall(r"€?\s*(\d{1,3}(?:\.\d{3})*,\d\d)", t or "")]


def quote(it, res, docs=None):
    """(fisso, ribassabile) dalla scheda letta: due importi scritti nella voce Importo che sommati danno la base di gara. Niente percentuali presunte."""
    import pag_settori as P
    v = it.get("valore") or 0
    f, r = P.quota_ribassabile(docs or [])
    if f and r and v and abs(f + r - v) <= max(5, .0001 * v):
        return f, r
    t = " ".join(p.get("v") or "" for p in (res or {}).get("punti") or [] if p.get("t") == "Importo")
    N = list(dict.fromkeys(_num(t)))
    for r in N:
        for f in N:
            if v and r < f and abs(f + r - v) <= max(5, .0001 * v) and re.search(r"ribass", t, re.I):
                return f, r
    return None, None


def blocco_conto(it, res, docs=None):
    f, r = quote(it, res, docs)
    if not f:
        return ""
    tot = f + r
    righe = "".join(f'<tr><td>{p}%</td><td style="text-align:right;white-space:nowrap"><b>{g.euro(tot - r * p / 100)}</b></td><td style="text-align:right;white-space:nowrap">− {g.euro(r * p / 100)}</td></tr>' for p in (0, 10, 20, 30, 40, 50, 75, 100))
    return (f'<div class="card" id="conto"><h2 style="margin-top:0;color:#007aff">Il compenso a ogni ribasso</h2><p>Il ribasso si fa solo su <b>{g.euro(r)}</b> ({g.virgola(round(r / tot * 100, 1))}% dell\'importo). '
            f'Gli altri <b>{g.euro(f)}</b> sono fissi.</p><div style="overflow-x:auto"><table class="u" style="margin-top:10px"><tr><th>Ribasso offerto</th><th style="text-align:right">Compenso</th><th style="text-align:right">Rinunci a</th></tr>{righe}</table></div>'
            '<p class="f" style="text-align:left;margin-top:12px">Solo il conto, non un consiglio d\'offerta. Prima di contributi, IVA e dei tuoi costi. Importi scritti nei documenti di gara.</p></div>')


def blocco_ribassi(a, it, spec):
    """Quanto hanno ribassato nelle gare più simili: fatti passati, con la metà centrale e quante volte è stata offerta tutta la quota ribassabile."""
    import pag_settori as P, statistics as st
    L = P.simili(a, it, S.TECNICI, spec, 12)
    if len(L) < 6:
        return ""
    R = sorted(x["rb"] for x in L)
    q = st.quantiles(R, n=4, method="inclusive")
    grandi = [x for x in P.indice()["esiti"][S.TECNICI] if x["rb"] is not None and (x["v"] or 0) >= 140_000]
    pieni = sum(abs(x["rb"] - 35) < .06 for x in grandi)
    m = max(60, R[-1])
    punti = "".join(f'<i style="position:absolute;left:{x / m * 100:.1f}%;top:9px;width:9px;height:9px;margin-left:-4px;border-radius:9px;background:#007aff;opacity:.75"></i>' for x in R)
    barra = (f'<div style="position:relative;height:28px;margin:16px 6px 4px"><i style="position:absolute;left:0;right:0;top:12px;height:3px;border-radius:3px;background:#e5e5ea"></i>'
             f'<i style="position:absolute;left:{q[0] / m * 100:.1f}%;width:{max(1, (q[2] - q[0]) / m * 100):.1f}%;top:7px;height:13px;border-radius:9px;background:#cfe4ff"></i>{punti}</div>'
             f'<div style="display:flex;justify-content:space-between;font-size:12px;color:#86868b"><span>0%</span><span>{g.virgola(round(m))}%</span></div>')
    pieno = (f'<p class="uff" style="margin-top:10px">Un dato utile: negli ultimi 12 mesi, in {pieni} gare tecniche su {len(grandi)} da 140.000 € in su, in tutta Italia, il ribasso sul totale è stato proprio del 35%. '
             'Dove si ribassa solo il 35% dell\'importo, vuol dire che chi ha vinto ha offerto tutta la quota ribassabile.</p>') if (it.get("valore") or 0) >= 140_000 and pieni else ""
    return (f'<div class="card" id="ribassi"><h2 style="margin-top:0;color:#007aff">Ribasso nelle {len(R)} gare più simili</h2><p>Metà delle gare è stata vinta con un ribasso tra <b>{g.virgola(round(q[0], 1))}%</b> e '
            f'<b>{g.virgola(round(q[2], 1))}%</b>; il più basso {g.virgola(round(R[0], 1))}%, il più alto {g.virgola(round(R[-1], 1))}%.</p>{barra}{pieno}'
            '<p class="f" style="text-align:left;margin-top:12px">Calcolato sull\'importo totale (base meno offerta vincente), non sulla sola quota ribassabile. Sono gare passate, non un consiglio d\'offerta. Avvisi ANAC degli ultimi 12 mesi (CC BY 4.0).</p></div>')


# (figura, come la chiedono i documenti, come si riconosce la prestazione nel titolo dell'incarico, nomi da escludere).
# Conta la prestazione affidata, non l'oggetto dei lavori: "consolidamento strutturale del viadotto" non dice che chi l'ha avuto è uno strutturista.
_CSP = r"coordina\w*[^.;]{0,40}sicurezza|\bc\.?s\.?[pe]\b"
_PROG = r"(?:progett\w+|calcol\w+|verific\w+|relazion\w+|direzion\w+)(?: \w+){0,2} "
RUOLI = (("Geologo", r"\bgeolog", r"\bgeologic[aoh]\w*|\bgeologo\b|\bgeologia\b|indagini geo\w+", None),
         ("Coordinatore della sicurezza", r"coordinator\w* (?:della |per la )?sicurezza|\bcs[pe]\b", _CSP, r"\bgeol\b"),
         ("Strutturista", r"struttur", _PROG + r"(?:delle )?struttur\w+|vulnerabilit\w+ sismic|verific\w+ sismic|collaudo static", r"\bgeol\b|\bgeo\b"),
         ("Impiantista", r"impiant", r"progett\w+(?: \w+){0,2} (?:(?:degli|di) )?impiant\w+", r"\bgeol\b"),
         ("Antincendio", r"antincendi", r"(?:progett\w+|scia|cpi|pratic\w+|c\.p\.i\.?)[^.;]{0,50}(?:antincendi|prevenzione incendi)|prevenzione incendi", r"\bgeol\b"),
         ("Archeologo", r"archeolog", r"(?:assistenza|sorveglianza|verific\w+|indagin\w+|relazion\w+)[^.;]{0,30}archeologic", None),
         ("Acustica", r"acustic", r"(?:progett\w+|valutazion\w+|relazion\w+|clima|impatto)[^.;]{0,30}acustic", r"\bgeol\b"))
_GENERICO = re.compile(r"^(?:societa'? tra professionisti|studio tecnico|raggruppamento.*|rtp?|ati|n\.?d\.?|-+)$", re.I)


def squadra(a, it, res, n=3):
    """Per ogni figura richiesta dai documenti: chi, nella stessa zona, ha avuto incarichi con quella prestazione negli ultimi 12 mesi."""
    import pag_settori as P
    t = " ".join(p.get("v") or "" for p in (res or {}).get("punti") or [] if p.get("t") == "Gruppo di lavoro")
    regs, prov, enti = set(S.regioni_di(a, it)), provincia(a, it), _province()[1]
    if not t or not regs:
        return []
    I, righe = P.indice(), []
    for cf, x in I["enti"][S.TECNICI].items():
        if x.get("reg") in regs:
            righe += [(r[0], x["nome"], cf, r[1], r[2]) for r in x["ult"]]
    righe += [(x["g"], x["ente"], x["cf"], x["t"], " + ".join(x["chi"])) for x in I["esiti"][S.TECNICI] if regs & set(x["reg"])]
    righe.sort(key=lambda r: (bool(prov) and enti.get(r[2]) == prov, r[0]), reverse=True)
    out = []
    for nome, serve, cerca, no in RUOLI:
        if not re.search(serve, t, re.I):
            continue
        V = {}
        for r in righe:
            chi = (r[4] or "").strip()
            if (not chi or "+" in chi or chi.upper() in g.RIMOZIONI or _GENERICO.match(chi) or (no and re.search(no, chi, re.I))
                    or not re.search(cerca, r[3] or "", re.I)):
                continue
            V.setdefault(_k(chi), r)
        if V:
            out.append((nome, list(V.values())[:n]))
    return out


def blocco_squadra(a, it, res):
    import pag_settori as P
    L = squadra(a, it, res)
    if not L:
        return ""
    corpo = ""
    for nome, V in L:
        corpo += (f'<h2>{nome}</h2><table class="u">' + "".join(
            f'<tr><td><b style="color:#1d1d1f">{g.html.escape(g.pubblico(chi))}</b><small style="font-size:12px">{g.html.escape(g._breve(P.succo(g.pulito(tit)), 130))} · {g.html.escape(g.ente_bello(ente or ""))} · {gg[8:10]}/{gg[5:7]}/{gg[:4]}</small></td></tr>'
            for gg, ente, cf, tit, chi in V) + "</table>")
    return ('<div class="card" id="squadra"><h2 style="margin-top:0;color:#007aff">Trova chi ti manca in squadra</h2><p class="uff">Le figure chieste dai documenti e chi, nella stessa zona, ha avuto da poco incarichi con quella prestazione '
            f'(prima la stessa provincia).</p>{corpo}<p class="f" style="text-align:left;margin-top:12px">Dagli avvisi ANAC degli ultimi 12 mesi (CC BY 4.0), scelti dal titolo dell\'incarico: verifica sempre titoli e disponibilità. Non è una nostra raccomandazione.</p></div>')
