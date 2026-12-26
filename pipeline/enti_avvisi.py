"""Avvisi piccoli letti sui siti degli enti (tools/siti_enti.py): quali interessano a un abbonato e sono ancora aperti.
Scadenza e data di pubblicazione solo se scritte nell'avviso: niente stime."""
import datetime as dt, gzip, html, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
FILE = "indici/siti_enti.json.gz"
PIATT = "indici/piattaforme.json.gz"          # albi e gare in corso delle piattaforme pubbliche (tools/piattaforme.py)
_R = lambda s: re.compile(s, re.I)
# non è un invito a partecipare: atti già conclusi, moduli, concorsi, bandi per cittadini
CHIUSO = _R(r"\bdetermin|affidamento diretto (?!previ)|aggiudicaz|\besit[oi]\b|graduatori|\bverbal|\bnomina\b|commissione|\bscadut|\brevoca|annullament|rettifica di|\bdecreto\b|\bdelibera|liquidazion|approvazione|impegno di spesa|contratto\b|convenzione|"
            r"elenco (?:degli )?(?:affidament|incarich|aggiudicat|ammess|invitat|imprese con)|chiusura|interruzion|ordinanz|elenchi ufficiali|pubblicazione dell.elenco")
MODULO = _R(r"^\W*(?:all(?:egato|\.)?\b|mod(?:ello|ulo|\.)|istanza|domanda|schema|fac ?-?simile|dichiaraz|disciplinare|capitolato|planimetr|dgue|informativa)|(?:formato|\.)(?:odt|docx?|rtf)\b|schema di (?:domanda|istanza)")
ALTRO = _R(r"elevata qualific|posizion\w* (?:di elevata|organizzativ)|codice di comportamento|post-?doc|assegn\w* di ricerca|collaborazion\w* (?:occasional|coordinat)|docen|dottorat|borsa|borse di|tirocin|assunzion|concorso pubblico|concorsi pubblic|mobilit[àa] (?:volont|estern)|personale|infermier|medic|farmac|"
           r"alienazion|vendita|cessione|locazion|concessione (?:in uso|d.uso|di spaz|del serviz)|in concessione|coprogettaz|\blogo\b|\bICT\b|informatic|software|commissari|commission|agronom|forestal|agrotecnic|notai|commercialist|co-progettaz|co-programm|terzo settore|associazion|volontariat|sponsor|contribut|asilo|nido\b|mensa|scolastic\w+ (?:trasport)|trasporto scolast|teson?rer|tesoreria|assicura|brok|"
           r"legal[ei]|avvocat|patrocin|revisor|OIV|nucleo di valutaz|organismo|sociale\b|sociali\b|assistent|educativ|centri estivi|soggiorn|natalizi|luminari|spettacol|eventi|mercat(?:o|ini) (?:settimanal|natal)|chiosc|bar\b|\bcustodia\b|sport|erasmus|servizio civile|famigli|cittadin|digital|anziani|disabil|"
           r"psicolog|giornalis|addetto stampa|DPO|data protection|medico competente|RSPP|legname|taglio|pascol|fida|usi civici|terreni|rating")
ELENCO = _R(r"(?:elenc\w+|albo|short ?list) .{0,80}(?:professionist|operator|ditte|impres|tecnic|ingegner|architett)")
INVITO = _R(r"manifestazion\w* (?:di |d.)\s?interesse|indagin\w* (?:esplorativ\w* )?di mercato|avviso (?:pubblico )?(?:esplorativ|di indagine)|(?:richiest\w*|acquisizione|ricerca) (?:di )?(?:preventiv|offert)|procedura (?:negoziata|aperta)|concorso di (?:progettazione|idee)|"
            r"(?:avviso|bando).{0,60}(?:affidamento|conferimento|incaric)|gara\b.{0,40}(?:lavori|affidamento)")
LAVORI = _R(r"\blavori (?:di|per|relativ|urgenti|edili)|\bopere (?:di|edil)|manutenzion\w* straordinari|ristrutturaz|asfalt|rifaciment|messa in sicurezza|riqualificazion|restauro|demolizion|ricostruzion|consolidament|realizzazione (?:di |del |della |dell.)(?:un[oa]? )?(?:nuov\w+ )?(?:oper|edific|scuol|strad|parchegg|marciapied|pavimentaz|ciclabil|impiant|ret[ei]\b)")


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
            if re.search(r"(?:gestione|affidamento) in concessione|concessione (?:in uso|d.uso|di valorizz)|finanza di progetto", det["testo"][:1500], re.I):     # non è un lavoro o un incarico: è una gestione
                continue
            s = settori_di(a)
            chi = (a["cf"], re.sub(r"\W+", "", a["t"].lower())[:90])
            if s and chi not in visti:
                visti.add(chi)
                out.append((dict(a, pub=pub), k, s))
        for a, k, s in da_piattaforme():
            chi = (re.sub(r"\W+", "", a["ente"].lower())[:25], re.sub(r"\W+", "", a["t"].lower())[:90])
            if chi not in visti:
                visti.add(chi)
                out.append((a, k, s))
        _D["a"] = out
    return _D["a"]


def _piatt():
    if "p" not in _D:
        _D["p"] = json.load(gzip.open(PIATT, "rt")) if os.path.exists(PIATT) else {}
    return _D["p"]


def _cig_anac(giorni=150):
    if "c" not in _D:
        import glob
        lim = (dt.date.today() - dt.timedelta(giorni)).strftime("%Y/%m/%d")
        _D["c"] = {i["cig"] for f in glob.glob("data/20*/*/*.json.gz") if f[5:15] >= lim for a in json.load(gzip.open(f, "rt")) for i in a.get("items") or [] if i.get("cig")}
    return _D["c"]


def _accenti(t):
    """Accenti e apostrofi rovinati dalla piattaforma (Ã¨ -> è)."""
    def f(m):
        try:
            return m[0].encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return m[0]
    return re.sub(r"[ \s]+", " ", re.sub(r"[\u0080-\u00ff]{2,}", f, t or "")).strip()


def _ente(x, v):
    """Nome dell'ente: dalla riga, altrimenti quello delle altre gare della stessa piattaforma (se è una sola)."""
    if x["ente"] and not re.match(r"(?:ufficio|uffici|settore|servizio|dipartimento|area|direzione|unit[àa]|u\.?o\.?)\b(?!.*ricostruzione)", x["ente"], re.I):
        return _accenti(x["ente"])
    if v.get("titolo") or len(v.get("enti") or {}) == 1:       # la riga dice solo l'ufficio: si usa il nome dell'ente
        return _accenti(v.get("titolo") or next(iter(v["enti"].values())))
    if x["ente"]:
        return _accenti(x["ente"])
    nomi = {g["ente"] for g in v.get("gare") or [] if g["ente"]} | set((v.get("enti") or {}).values())
    com = [n for n in nomi if re.search(r"^(?:comune|provincia|citt|unione|azienda|consorzio|universit|regione|asl|a\.?s)", n, re.I)]
    if len(nomi) == 1 or len(com) == 1:
        return _accenti(com[0] if len(com) == 1 else nomi.pop())
    return _accenti(v.get("titolo") or next(iter((v.get("enti") or {}).values()), ""))


def _regione(ente, reg_host):
    """Regione dell'ente: dal suo nome quando è un comune o una provincia, altrimenti quella prevalente della piattaforma (solo se non è condivisa)."""
    import garapronta as g, settori as S
    r = S.regioni_di({"ente": ente}, {}) or ([g._COMUNI[g._norm(ente)]] if g._norm(ente) in g._COMUNI else [])
    return r[0] if r else reg_host


def da_piattaforme():
    """Indagini di mercato e richieste di preventivo aperte a tutti che ANAC non riporta. Le procedure a inviti e gli affidamenti diretti restano fuori: lì partecipa solo chi è chiamato."""
    out, oggi = [], dt.date.today().isoformat()
    for h, v in _piatt().items():
        for x in v.get("gare") or []:
            if x["scad"] < oggi or x["stato"] != "Pubblicato" or not (x["fase"] == "Indagine" or re.search("preventivo aperta|^Aperta", x["proc"])):
                continue
            if set(x["cig"]) & _cig_anac() or ALTRO.search(x["t"]) or CHIUSO.search(re.sub(r"approvazione avviso", "", x["t"], flags=re.I)[:60]):
                continue
            s = _settori_nat(x["t"], x["nat"], x["u"])
            ente = _ente(x, v)
            reg = _regione(ente, None if "asmecomm" in h else v.get("reg"))
            if s and reg:
                out.append(({"t": x["t"], "u": x["u"], "ente": ente, "cf": "", "reg": reg, "pub": x["pub"], "visto": "", "imp": x["imp"], "det": {"scad": x["scad"], "ora": x["ora"]}}, "invito", s))
    return out


def _settori_nat(t, nat, k):
    import settori as S
    n = "Servizi" if nat.lower().startswith("serviz") else nat
    r = S.di({"id": k, "tipologia": "INDAGINI_DI_MERCATO_SOTTO_SOGLIA", "titolo": "", "ente": ""}, {"cig": None, "natura": n, "descr": t, "cpv": "", "cat": []}) or (S._dal_testo(t) if n == "Servizi" else None)
    if r:
        return {r[0]: r[1]}
    if nat.lower() == "servizi tecnici":
        return {S.TECNICI: ["Altri servizi tecnici"]}
    return {"Lavori edili": []} if n == "Lavori" else {}


def albi():
    """Elenchi di professionisti e imprese che sulla piattaforma dell'ente risultano aperti alle iscrizioni: [(albo, {settore: ...})]"""
    if "albi" not in _D:
        import settori as S
        out, visti = [], set()
        for h, v in _piatt().items():
            for x in v.get("albi") or []:
                x = dict(x, t=_accenti(x["t"]))
                t = re.split(r"fatta eccezione|ad (?:esclusione|eccezione)|con esclusione|esclus[ie]", x["t"], flags=re.I)[0]
                if x["stato"] != "Pubblicato" or len(t) < 6 or re.search(r"commission|commissar|parchimetr|scuolabus|autovettur|veicol|autobus|pneumatic|morosit|esperti in|comunicazione istituz|pubblicit|componenti (?:di|del)|collegio consultivo|avvocat|legal[ei]|^aggiornament|agronom|forestal|agrotecnic|notai|commercialist|assicura|sociale\b|sociali\b|sanitar|medic|assistent|rating", t[:260], re.I):
                    continue
                s = {}
                tec = re.search(r"ingegner|architett|servizi tecnici|\bSIA\b|progettazion|geolog|geometr|collaud|direzione (?:dei )?lavori|studi (?:di impatto|ambiental)|verific\w+ (?:del progett|progett|preliminare)|professionist\w* tecnic|tecnici", t, re.I)
                gen = re.search(r"operator\w* economic|impres[ae]|fornitor|ditte|appaltator|professionist|lavori(?:,| e|/) ?(?:servizi|forniture)|lavori (?:di importo|pubblici)", t, re.I)
                verde = re.search(r"zone verdi|aree verdi|del verde|potatur", t, re.I)
                if tec or (x["tip"] == "P" and gen):
                    s[S.TECNICI] = []
                if x["tip"] == "F" and not verde:
                    nudo = re.sub(r"albo\w* (?:dei |degli |unico |telematico )*(?:fornitori|operatori)|elenco fornitori", " ", t, flags=re.I)
                    solo = re.search(r"operatori economici di (?:servizi|forniture) di cui|sezione (?:\w+ ?[-–] ?)?(?:servizi|forniture)", t, re.I) or (re.search(r"fornitur|serviz|\bbeni\b", nudo, re.I) and not re.search(r"\blavori\b|\bopere\b|manutenz", nudo, re.I))
                    imp = S._spec(S._T_IMP, t) or re.search(r"\bimpiant|OG ?1[01]|OS ?(?:28|30|3)\b", t, re.I)
                    if re.search(r"\blavori\b|\bopere\b|manto stradale|\bO[GS] ?\d", t, re.I) or (gen and not tec and not solo):
                        s["Lavori edili"] = []
                    if imp or (gen and not solo and not tec):
                        s[S.IMPIANTI] = []
                    if imp and not gen:
                        s.pop("Lavori edili", None)
                ente = _ente(x, v)
                reg = _regione(ente, None if "asmecomm" in h else v.get("reg"))
                k = (ente.lower(), re.sub(r"\W+", "", x["t"].lower())[:160])
                if s and reg and ente and k not in visti:
                    visti.add(k)
                    out.append((dict(x, ente=ente, reg=reg, letto=v.get("albi_letti")), s))
        _D["albi"] = sorted(out, key=lambda z: z[0]["pub"], reverse=True)
    return _D["albi"]


def _slug(t):
    return re.sub(r"[^a-z]+", "-", t.lower()).strip("-")


def scrivi_pagine():
    """g/elenchi/<regione>.html: tutti gli elenchi aperti di una regione, divisi per settore."""
    import garapronta as g, collections
    per = collections.defaultdict(list)
    for a, s in albi():
        per[a["reg"]].append((a, s))
    os.makedirs("g/elenchi", exist_ok=True)
    e = html.escape
    for reg, L in per.items():
        corpo = ""
        for sett, nome in (("Lavori edili", "Imprese edili"), ("Impianti e manutenzioni", "Impianti e manutenzioni"), ("Servizi tecnici", "Professionisti e studi tecnici")):
            M = [a for a, s in L if sett in s]
            if M:
                corpo += f'<h2 id="{_slug(sett)}">{nome} <span>{len(M)}</span></h2>' + "".join(
                    f'<a class="r" href="{e(a["u"])}" rel="noopener"><b>{e(g.ente_bello(a["ente"]))}</b><p>{e(g._breve(pulito(a["t"]), 260))}</p><small>Avviso del {dt.date.fromisoformat(a["pub"]):%d/%m/%Y} · vai all\'elenco ›</small></a>' if a["pub"] else
                    f'<a class="r" href="{e(a["u"])}" rel="noopener"><b>{e(g.ente_bello(a["ente"]))}</b><p>{e(g._breve(pulito(a["t"]), 260))}</p><small>vai all\'elenco ›</small></a>' for a in M)
        letto = max((a["letto"] or "" for a, _ in L), default="")
        open(f"g/elenchi/{_slug(reg)}.html", "w", encoding="utf-8").write(f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>Elenchi aperti · {e(reg)} · GaraPronta</title>
<style>body{{margin:0;background:#f5f5f7;color:#1d1d1f;font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;-webkit-font-smoothing:antialiased;overflow-wrap:anywhere}}main{{max-width:720px;margin:auto;padding:28px 18px 60px}}
.t{{font-size:13px;font-weight:600;color:#007aff;text-decoration:none}}h1{{font-size:34px;line-height:1.08;letter-spacing:-.035em;margin:14px 0 10px}}main>p{{color:#6e6e73;margin:0 0 8px}}h2{{font-size:22px;letter-spacing:-.02em;margin:34px 0 12px}}h2 span{{color:#86868b;font-weight:500}}
.r{{display:block;background:#fff;border:1px solid #ececf0;border-radius:18px;padding:16px 18px;margin:0 0 10px;color:inherit;text-decoration:none}}.r p{{margin:5px 0 8px;font-size:15px}}.r small{{color:#007aff;font-weight:600;font-size:13px}}</style></head><body><main>
<a class="t" href="{g.SITE}">GaraPronta</a><h1>Elenchi a cui iscriversi in {e(reg)}</h1><p>Sotto certe soglie gli enti scelgono chi invitare dai propri elenchi. Questi risultano aperti alle iscrizioni sulle piattaforme pubbliche degli enti (ultimo controllo {dt.date.fromisoformat(letto):%d/%m/%Y}).</p>
<p>Non sono tutti gli elenchi d'Italia: mancano gli enti che usano piattaforme non consultabili dai programmi. Requisiti e scadenze sono nell'avviso.</p>{corpo}</main></body></html>""" if letto else "")
    print("pagine elenchi", len(per), "albi", sum(map(len, per.values())))


def blocco_albi(u, n=6):
    """Il lunedì tutti gli elenchi della zona; gli altri giorni solo quelli usciti negli ultimi 7 giorni."""
    import garapronta as g, pag_settori as P
    regs, mio, oggi = g.regioni_di(u), u.get("settore") or "Lavori edili", dt.date.today()
    L = [a for a, s in albi() if mio in s and (not regs or a["reg"] in regs)]
    nuovi = [a for a in L if a["pub"] and a["pub"] >= (oggi - dt.timedelta(7)).isoformat()]
    lun = oggi.weekday() == 0 or bool(u.get("professione")) or os.environ.get("MAPPA") == "1"
    M = L if lun else nuovi
    if u.get("provincia"):      # prima gli elenchi degli enti nella provincia dell'iscritto
        import tecnici as T
        com, pv = T._province()[0], T._kp(u["provincia"])
        M = sorted(M, key=lambda a: not (com.get(T._k(re.sub(r"^(?:comune|citta'?|città|provincia|unione montana|unione|amministrazione comunale|amministrazione provinciale)\s+(?:di|dell'|del|della)?\s*", "", a["ente"], flags=re.I))) == pv or pv in T._k(a["ente"])))
    if not M:
        return ""
    per, uno = {}, []      # un ente con molte sezioni occupa una riga sola
    for a in M:
        per.setdefault((a["ente"].lower(), a["reg"]), []).append(a)
    for G in per.values():
        k = len(G) - 1
        uno.append(dict(G[0], altre=f" · e altre {k} sezioni" if k > 1 else " · e un'altra sezione" if k else ""))
    M = uno
    r = "".join(P._riga(f'{P.e(g.ente_bello(a["ente"]))} · {P.e(a["reg"])}{a["altre"]}', g._breve(pulito(a["t"]), 170), f'{"avviso del " + dt.date.fromisoformat(a["pub"]).strftime("%d/%m/%Y") + " · " if a["pub"] else ""}<a href="{P.e(a["u"])}" style="color:{g.BLU};font-weight:600;text-decoration:none">vai all\'elenco ›</a>', a["u"]) for a in M[:n])
    altre = " ".join(f'<a href="{g.SITE}g/elenchi/{_slug(x)}.html#{_slug(mio)}" style="color:{g.BLU};font-size:14px;font-weight:600;text-decoration:none">Tutti in {P.e(x)} →</a>&nbsp;&nbsp;' for x in dict.fromkeys(a["reg"] for a in L)) if regs else ""
    return g.titolo_sezione("Elenchi aperti", "Dove iscriverti per farti chiamare", f'{len(L)} elenchi {"di imprese" if mio != "Servizi tecnici" else "di professionisti"} aperti nella tua zona: gli enti invitano chi è iscritto.' if lun else "Usciti negli ultimi 7 giorni nella tua zona.") + P._TAB.format(r, f'<div style="padding-top:10px">{altre}</div>')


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
    return g.titolo_sezione("Fuori da ANAC", "Avvisi piccoli che su ANAC non trovi", "Letti sui siti e sulle piattaforme degli enti della tua zona, ancora aperti. Apri l'avviso ufficiale prima di candidarti.") + \
        P._TAB.format(r, f'<div style="font-size:12px;color:{g.INK3};padding-top:10px">e altri {len(L) - n}.</div>' if len(L) > n else "")


if __name__ == "__main__":
    scrivi_pagine()
