"""Avvisi piccoli letti sui siti degli enti (tools/siti_enti.py): quali interessano a un abbonato e sono ancora aperti.
Scadenza e data di pubblicazione solo se scritte nell'avviso: niente stime."""
import datetime as dt, gzip, html, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
FILE = "indici/siti_enti.json.gz"
_R = lambda s: re.compile(s, re.I)
# non è un invito a partecipare: atti già conclusi, moduli, concorsi, bandi per cittadini
CHIUSO = _R(r"\bdetermin|affidamento diretto (?!previ)|aggiudicaz|\besit[oi]\b|graduatori|\bverbal|\bnomina\b|commissione|\bscadut|\brevoca|annullament|rettifica di|\bdecreto\b|\bdelibera|liquidazion|approvazione|impegno di spesa|contratto\b|convenzione|"
            r"elenco (?:degli )?(?:affidament|incarich|aggiudicat|ammess|invitat|imprese con)|chiusura|interruzion|ordinanz|elenchi ufficiali|pubblicazione dell.elenco")
MODULO = _R(r"^\W*(?:all(?:egato|\.)?\b|mod(?:ello|ulo|\.)|istanza|domanda|schema|fac ?-?simile|dichiaraz|disciplinare|capitolato|planimetr|dgue|informativa)|(?:formato|\.)(?:odt|docx?|rtf)\b|schema di (?:domanda|istanza)")
ALTRO = _R(r"elevata qualific|posizion\w* (?:di elevata|organizzativ)|codice di comportamento|post-?doc|assegn\w* di ricerca|collaborazion\w* (?:occasional|coordinat)|docen|dottorat|borsa|borse di|tirocin|assunzion|concorso pubblico|concorsi pubblic|mobilit[àa] (?:volont|estern)|personale|infermier|medic|farmac|"
           r"alienazion|vendita|cessione|locazion|concessione (?:in uso|d.uso|di spaz|del serviz)|in concessione|coprogettaz|co-progettaz|co-programm|terzo settore|associazion|volontariat|sponsor|contribut|asilo|nido\b|mensa|scolastic\w+ (?:trasport)|trasporto scolast|teson?rer|tesoreria|assicura|brok|"
           r"legal[ei]|avvocat|patrocin|revisor|OIV|nucleo di valutaz|organismo|sociale\b|sociali\b|assistent|educativ|centri estivi|soggiorn|natalizi|luminari|spettacol|eventi|mercat(?:o|ini) (?:settimanal|natal)|chiosc|bar\b|\bcustodia\b|sport|erasmus|servizio civile|famigli|cittadin|digital|anziani|disabil|"
           r"psicolog|giornalis|addetto stampa|DPO|data protection|medico competente|RSPP|legname|taglio|pascol|fida|usi civici|terreni|rating")
ELENCO = _R(r"(?:elenc\w+|albo|short ?list) .{0,80}(?:professionist|operator|ditte|impres|tecnic|ingegner|architett)")
INVITO = _R(r"manifestazion\w* (?:di |d.)\s?interesse|indagin\w* (?:esplorativ\w* )?di mercato|avviso (?:pubblico )?(?:esplorativ|di indagine)|(?:richiest\w*|acquisizione|ricerca) (?:di )?(?:preventiv|offert)|procedura (?:negoziata|aperta)|concorso di (?:progettazione|idee)|"
            r"(?:avviso|bando).{0,60}(?:affidamento|conferimento|incaric)|gara\b.{0,40}(?:lavori|affidamento)")
LAVORI = _R(r"\blavori (?:di|per|relativ|urgenti|edili)|\bopere (?:di|edil)|manutenzion\w* straordinari|ristrutturaz|asfalt|rifaciment|messa in sicurezza|riqualificazion|restauro|demolizion|ricostruzion|consolidament|realizzazione (?:di|del|dell)")


def tipo(a):
    """'invito', 'elenco' oppure None (scartato dal titolo)."""
    t = a["t"]
    if CHIUSO.search(t) or MODULO.search(t) or re.search(r"/(?:determin|delibere|provvediment)", a["u"], re.I):
        return None
    if ELENCO.search(t):
        return "elenco"
    return "invito" if INVITO.search(t) else None


def settori_di(a):
    """Settori di un avviso dal suo titolo (e dall'inizio del testo letto nella pagina, solo se il titolo è generico)."""
    import settori as S
    t = html.unescape(a["t"])
    det = (a.get("det") or {}).get("testo", "")
    def prova(t):
        if ALTRO.search(t):
            return None
        out = {}
        for nat in ("Servizi", "Lavori"):
            r = S.di({"id": a["u"] + nat + str(len(t)), "tipologia": "INDAGINI_DI_MERCATO_SOTTO_SOGLIA", "titolo": "", "ente": a["ente"]}, {"cig": None, "natura": nat, "descr": t, "cpv": "", "cat": []}) or \
                (S._dal_testo(t) if nat == "Servizi" else None)
            if r:
                out.setdefault(r[0], r[1])
        if S.TECNICI not in out and LAVORI.search(t):
            out.setdefault("Lavori edili", [])
        if tipo(a) == "elenco" and not out and re.search(r"operator\w* economic|impres|ditte", t, re.I):
            out = {"Lavori edili": [], S.IMPIANTI: []}
        if tipo(a) == "elenco" and re.search(r"ingegner|architett|servizi tecnici|professionist\w* tecnic|tecnici", t, re.I):
            out.setdefault(S.TECNICI, ["Altri servizi tecnici"])
        return out
    r = prova(t)
    if r is None or r:
        return r or {}
    return prova(t + " " + det[:700]) or {} if det else {}


_G = r"(\d{1,2})(?:[/.-](\d{1,2})[/.-]|\s*°?\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+)(20\d\d)"
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()


def _data(m):
    try:
        return dt.date(int(m[-1]), int(m[-3]) if m[-3] else MESI.index(m[-2].lower()) + 1, int(m[-4]))
    except (ValueError, TypeError):
        return None


def scadenza(testo):
    """Termine per candidarsi, solo se il testo lo dice in modo esplicito. Con più termini diversi non si sceglie: vuoto."""
    out = set()
    for m in re.finditer(r"(?:entro(?: e non oltre)?|non oltre|termine (?:ultimo |perentorio )?(?:di |per la |per )?(?:presentazione|ricezione|scadenza)[^.]{0,60}?|scadenza(?: presentazione)?[^.\d]{0,50}?|pervenire[^.]{0,140}?(?:entro|giorno))"
                         r"[^\d]{0,60}?(?:(?:ore|h\.?)\s*(\d{1,2})(?:[:.,](\d\d))?[^\d]{0,50}?)?" + _G, testo or "", re.I):
        d = _data(m.groups())
        if d:
            out.add((d, f"{int(m[1]):02d}:{m[2] or '00'}" if m[1] and int(m[1]) < 25 else ""))
    gg = {d for d, _ in out}
    if len(gg) != 1:
        return None, ""
    ore = {o for _, o in out if o}
    return gg.pop().isoformat(), ore.pop() if len(ore) == 1 else ""


def pubblicato(testo):
    m = re.search(r"(?:data(?: di)?(?: inizio)? pubblicazione|pubblicat[oa](?: il| in data)?|data\s*:)[^\d]{0,30}?" + _G, testo or "", re.I)
    d = _data(m.groups()) if m else None
    return d.isoformat() if d and d <= dt.date.today() else ""


_D = {}


def aperti():
    """[(avviso, tipo, {settore: specialità})] ancora aperti e non già presenti su ANAC."""
    if "a" not in _D:
        D = json.load(gzip.open(FILE, "rt")) if os.path.exists(FILE) else {"avvisi": {}}
        oggi, out, visti = dt.date.today(), [], set()
        for a in D["avvisi"].values():
            k, det = tipo(a), a.get("det")
            if not k or not det or det.get("anac") or not det.get("testo"):
                continue
            pub = det.get("pub") or (a["g"] if a.get("g") and a["g"] <= oggi.isoformat() else "") or ("" if a.get("base") else a["visto"])
            if det.get("scad"):
                if det["scad"] < oggi.isoformat():
                    continue
            elif not pub or (oggi - dt.date.fromisoformat(pub)).days > (45 if k == "elenco" else 15):
                continue
            s = settori_di(a)
            chi = (a["cf"], re.sub(r"\W+", "", a["t"].lower())[:90])
            if s and chi not in visti:
                visti.add(chi)
                out.append((dict(a, pub=pub), k, s))
        _D["a"] = out
    return _D["a"]


def per_utente(u):
    import garapronta as g
    regs, mio = set(g.regioni_di(u)), u.get("settore") or "Lavori edili"
    L = [(a, k, s[mio]) for a, k, s in aperti() if mio in s and (not regs or a["reg"] in regs) and (not u.get("specialita") or not s[mio] or set(u["specialita"]) & set(s[mio]))]
    return sorted(L, key=lambda x: (x[1] == "elenco", x[0]["det"].get("scad") or "9999"))


def pulito(t):
    t = re.sub(r"^(?:vai alla pagina:?|leggi di più:?|vai a|scopri di più su)\s*", "", html.unescape(t), flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


def blocco(u, n=8):
    import garapronta as g, pag_settori as P
    L = per_utente(u)
    if not L:
        return ""
    r = ""
    for a, k, s in L[:n]:
        d, q = g.giorni_a(a["det"].get("scad") or "")
        quando = f'<b style="color:#c2410c">scade {"oggi" if q == 0 else "domani" if q == 1 else f"il {d:%d/%m} · {q} gg"}</b>{(" ore " + a["det"]["ora"]) if a["det"].get("ora") else ""}' if d else "scadenza: leggila nell'avviso"
        nuovo = ' · <b>nuovo</b>' if a["visto"] == dt.date.today().isoformat() and not a.get("base") else ""
        r += P._riga(f'{P.e(g.ente_bello(a["ente"]))} · {P.e(a["reg"])}{nuovo}', g._breve(pulito(a["t"]), 190), f'{"Elenco a cui iscriversi" if k == "elenco" else "Avviso a cui candidarsi"} · {quando} · <a href="{P.e(a["u"])}" style="color:{g.BLU};font-weight:600;text-decoration:none">avviso dell\'ente ›</a>', a["u"])
    return g.titolo_sezione("Solo sul sito dell'ente", "Avvisi piccoli che su ANAC non trovi", "Letti stanotte sui siti degli enti della tua zona, ancora aperti. Apri l'avviso ufficiale prima di candidarti.") + \
        P._TAB.format(r, f'<div style="font-size:12px;color:{g.INK3};padding-top:10px">e altri {len(L) - n}.</div>' if len(L) > n else "")
