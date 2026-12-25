"""SETTORI OLTRE AI LAVORI EDILI (dal 25/12/2026): "Impianti e manutenzioni" e "Servizi tecnici".

Come si riconosce il settore di una gara:
  1. gare e indagini: categoria europea ufficiale (CPV), scritta su quasi tutti gli avvisi ANAC. Il testo serve solo quando il CPV è generico
  2. affidamenti diretti ed elenchi: ANAC non dà il CPV, quindi regole severe sul testo (meglio perderne uno che mandarne uno sbagliato)
  3. un impiantista partecipa anche ai LAVORI delle categorie impiantistiche (OG 11, OS 30, OS 28...): entrano nel suo settore

  di(a, it)  -> (settore, [specialità]) oppure None
"""
import re

IMPIANTI, TECNICI = "Impianti e manutenzioni", "Servizi tecnici"
ATTIVI = (IMPIANTI, TECNICI)
_R = lambda s: re.compile(s, re.I)

SPECIALITA = {
    IMPIANTI: ["Elettrici e illuminazione", "Termici, idraulici e clima", "Antincendio", "Ascensori", "Sicurezza e videosorveglianza",
               "Acqua e depurazione", "Manutenzione edifici"],
    TECNICI: ["Direzione lavori e sicurezza", "Progettazione", "Collaudi e verifiche", "Geologia, indagini e rilievi", "Urbanistica e catasto",
              "Altri servizi tecnici"],
}
# categorie SOA dei lavori che interessano un impiantista
SOA_IMPIANTI = {"OG 9": 0, "OG 10": 0, "OS 30": 0, "OS 3": 1, "OS 28": 1, "OS 4": 3, "OS 5": 4, "OS 19": 4, "OG 6": None, "OS 22": 5, "OG 11": (0, 1, 2)}

# ---------------------------------------------------------------- fuori settore: vincono su tutto
_NO_IMP = _R(r"medic|chirurg|sanitar|diagnost|raggi x|radiolog|ecograf|odontoiat|protes|veicol|autobus|automobil|autovettur|automezz|camion|\bnav[ei]\b|navale|natant|"
             r"aeromobil|elicotter|locomotiv|ferrovi|rotabil|rotaie|pneumatic|carrozzer|software|informatic|applicativ|personal computer|macchine per ufficio|"
             r"fotocopiat|stampant|laborator|strumentazione scientific|bilance|armi\b|arma\b|parchi giochi|\bgiochi\b|zone verdi|aree verdi|\bverde\b|giardin|\balber(?!g)|"
             r"cimiter|(?:campo|centro|palazzetto|struttura|impiant[oi]) (?:polivalent\w+ )?sportiv|palestr|smaltiment|fangh|vegetazion|arginal|\balveo|corsi d.acqua|train ?scanner|carrell|transpallet|cappe\b|centralino|votiv|legale\b|piscin|balnear|\bmobili\b|arred|musical|orolog|segnaletic|manto stradal|(?<!illuminazione )stradale\b|strade\b|\bsosta\b|autostrad|neve|cucin|ristorazion|lavatric|"
             r"audiovis|televisiv|radiocomunic|distributori automat|parcometr|escavator|trattor|mezzi d.opera|attrezzature agricol|biciclett|sito web|siti web|hosting|"
             r"assistenza domicil|formazion|\bcorsi\b|\bcorso (?:di|per|base|online)\b|rifiut|spurgo|pulizi|vigilanza armata|guardiania|portierat|brokera|assicuraz|contabil|protocollo")
_NO_TEC = _R(r"progettazione (?:grafic|educativ|didattic|social|europe|formativ|cultural|multimedial|editorial|di sit)|co-?progettazion|europrogettazion|grafic[oai]|sito web|"
             r"siti web|software|applicativ|ricerca e sviluppo|formazion|\bcorsi\b|\bcorso (?:di|per|base|online)\b|didattic|social[ei]\b|ferroviaria$|medic|sanitari[oa]\b|assistenza domicil|"
             r"direzione artistic|direttore artistic|direzione musical|direzione sanitar|direzione scientific|spettacol|mostra\b|museal|teatral|marketing|comunicazione|"
             r"assicuraz|polizz|verifica contabil|veicol|contator|estintor|assistenza legale|supporto legale|DAE\b|defibrill|allestiment|sperimentazion|museo|videomapping|dell.evento|stragiudizial|\bnave\b|piattaforma web|logistica|nido\b|mensa|refezion|tribut|"
             r"consulenza gestional|risorse umane|clinic|farmac|RSPP|responsabile del servizio di prevenzione|DPO\b|protezione dei dati|medico competente")

# ---------------------------------------------------------------- CPV (testo ufficiale)
_CPV_TEC = _R(r"ingegner|architett|progettazione (?:tecnica|di edific|di ponti|di impiant|di strutt|di sistemi elett|di condutt|di autostr|di fond|di strad)|"
              r"supervisione (?:di|dei|del) (?:progett|lavor|cantier)|gestione connessi alla costruz|controllo di costruz|controllo del cantier|collaudo e verifica di edific|"
              r"ispezione (?:tecnic|di edific|di pont)|servizi di (?:collaudo tecnico|ispezione e collaudo tecnic|controllo tecnico|prova tecnica|analisi o consulenza tecnica)|"
              r"verifica della progettaz|geolog|geotec|geofisic|topograf|catastal|cartograf|urbanistic|pianificazione urban|paesaggist|"
              r"consulenza (?:ingegneristica|in efficienza energ)|preparazione di progetti|ideazione tecnica|studi di fattibilit|sondagg|perforazione di pozzi di prova|"
              r"rilevament|prospezion|direzione (?:dei )?lavori|stima dei costi|misurazione di (?:edif|quantit)|coordinamento della sicurezza|salute e sicurezza$")
_CPV_TEC_GENERICI = _R(r"^servizi tecnici$|servizi di supporto tecnico|servizi di assistenza tecnica$|servizi scientifici e tecnici|consulenza di valutazione|servizi di periti|"
                       r"consulenza in materia di sicurezza|controllo di rischi|certificazione$|servizi per le imprese|servizi di consulenza$|gestione di progetti")
_CPV_IMP = [
    (0, _R(r"impianti elettric|attrezzature elettric|illuminazion|semafor|gruppi elettrogeni|generatori|trasformator|distribuzione elettric|fotovoltaic|solar")),
    (1, _R(r"riscaldament|caldai|teleriscald|raffreddament|condizionament|climatizz|ventilaz|idraulic|apparecchiature a gas|impianti di edifici|impianti meccanici|bruciator")),
    (2, _R(r"antincendio|estintor")),
    (3, _R(r"ascensor|scale mobili|montacarich")),
    (4, _R(r"videosorvegl|sistem[ai] di allarm|attrezzature di sicurezza|registrazione delle presenze|controllo accessi|antintrus")),
    (5, _R(r"impianti di depurazione|acque reflue|pompe|purificazione dell.acqua|contatori d.acqua")),
    (6, _R(r"manutenzione di edifici|amministrazione di edifici e gestione impianti|gestione impianti$|manutenzione di impianti di edifici|manutenzione di terreni e edif")),
]
_CPV_IMP_GENERICI = _R(r"^(?:servizi di )?riparazione e manutenzione(?: vari| di impianti)?$|riparazione e manutenzione vari|manutenzione preventiva|macchinari elettric|"
                       r"^servizi di installazione|servizi di manutenzione di sistemi$|servizi energetici|gestione energia|manutenzione di macchinari$|macchinari non elettric|lavori di manutenz")

# ---------------------------------------------------------------- testo
_T_IMP = [
    (0, _R(r"impiant\w+ (?:di )?(?:elettric|illuminaz|fotovolt|speciali elettric)|impianti? elettro|illuminazione pubblica|pubblica illuminazion|punti luce|elettricist|gruppo elettrogen|gruppi elettrogen|"
              r"cabin[ae] (?:elettric|MT|di trasformaz)|messa a terra|quadr[oi] elettric|corpi illuminant|lampad|semaforic|gruppi? di continuit|\bUPS\b")),
    (1, _R(r"impiant\w+ (?:di )?(?:termic|termoidraul|idraul|idric|idrosanit|idrico|riscaldam|climatizz|condizionam|raffrescam|trattamento aria|gas\b|meccanic|aeraulic)|caldai|centrale termica|"
              r"centrali termiche|terzo responsabile|climatizz|condizionator|condizionamento|pomp[ae] di calore|gruppo frigo|gruppi frigo|\bchiller\b|fan ?coil|termoidraul|idraulic[oi]\b|boiler|scaldabagn|\bUTA\b|split\b")),
    (2, _R(r"anti-?i?ncendi|estintor|rilevazione fumi|rivelazione (?:fumi|incend)|idrant|porte REI|spegnimento")),
    (3, _R(r"ascensor|elevator|montacarich|servoscal|piattaform\w+ elevatric|scale mobili|montascal")),
    (4, _R(r"videosorvegl|antintrusion|anti-intrusion|impiant\w+ (?:di )?allarm|sistem[ai] di allarm|controllo accessi|citofon|telecamer|lettura targhe")),
    (5, _R(r"depurator|impiant\w+ (?:di )?(?:depuraz|sollevam|potabilizz)|autoclav|elettropomp|acquedott|addolcitor")),
    (6, _R(r"manutenzion\w+ edil|manutenzion\w+ (?:ordinari\w+ |straordinari\w+ |full risk |e |programmat\w+ |edil\w+ |ed |del |della |degli |delle |dei |dell.)*(?:immobil|edific|stabil[ei]\b|fabbricat|alloggi|patrimonio (?:edil|immobil|comunal)|plessi|scuol)|"
              r"global service|facility management|infissi|serrament|cancell[oi] automatic|porte automatic|opere (?:edil|da fabbro|da imbianchin|da falegnam)|minuto mantenimento|minuta manutenzion")),
]
_AZIONE_IMP = _R(r"manutenz|riparaz|installaz|conduzion|gestione|revision|verific|sostituz|fornitura e posa|assistenza tecnic|pronto intervento|adeguament|interven|controllo|terzo responsabile|global service|"
                 r"facility|minuto mantenim|ripristin|collaud|impiant")
_T_TEC = [
    (0, _R(r"direzione (?:dei |de |di )?lavori|direttore (?:dei |de )?lavori|direzione (?:dell.)?esecuzione|direttore (?:dell.)?esecuzione|direttore operativo|ispettore di cantiere|\bD\.? ?L\.?L?\.?\b(?= e | ed|,)|"
              r"coordina\w+ (?:della |per la |alla |in materia di )?sicurezza|\bC\.?S\.?[EP]\.?\b|sicurezza in fase di (?:progett|esec)|contabilit[àa] (?:dei )?lavori|misura e contabilit")),
    (1, _R(r"progettazion\w* (?:di fattibilit|definitiv|esecutiv|preliminar|architetton|struttural|impiantist|antincend|acustic|illumino|integral|tecnic)|progett[oi] (?:di fattibilit|esecutiv|definitiv|preliminar)|"
              r"\bP\.?F\.?T\.?E\.?\b|\bD\.?I\.?P\.?\b|documento di (?:indirizzo alla progettaz|fattibilit)|studio di fattibilit|perizi\w+ di variant|servizi\w* (?:di |attinenti all.)?(?:ingegneria|architettura)|"
              # "progettazione" da sola vale solo se si parla di opere: c'è anche quella di eventi, corsi e prodotti
              r"progettazion.{0,160}?\b(?:lavori|opere|direzione|sicurezza|CS[EP]|edifici|impiant|intervent|strad|scuol|ponte|ristruttur|riqualific|restaur|adeguament|efficientament|ampliament|fabbricat)")),
    (2, _R(r"collaudo (?:static|tecnic|in corso|final)|collaudator|collaudo\b.{0,40}(?:oper|lavor|scuol|ponte|edific)|verific\w+ (?:di |della |del |preventiva della |preventiva )?(?:vulnerabilit|sismic|progett|struttural|strutture)|vulnerabilit[àa] sismic|"
              r"validazione (?:del )?progett|certificat\w+ (?:di )?idoneit[àa] static|attestat\w+ (?:di )?prestazione energ|diagnosi energetic|prove (?:di carico|sui materiali|geotecn|struttural)|agibilit")),
    (3, _R(r"geolog|geotecnic|geognostic|sondagg|rilievo|rilievi (?!fonom)|topografic|georadar|laser scanner|indagini (?:struttural|diagnostic|ambiental|archeolog|sismic|geo)|(?:sorveglianza|assistenza|indagin\w+|verifica|relazione) (?:preventiva )?archeolog\w+|bonifica bellica|caratterizzazione (?:ambient|terre|dei? suol|del sito)|monitoraggio (?:struttural|geotec)")),
    (4, _R(r"catast|frazionament|accatast|urbanistic|piano regolator|\bP\.?R\.?G\.?\b|\bP\.?U\.?[GCMA]\.?\b(?= |\b)|variante (?:al|urban)|pianificazion|\bV\.?A\.?S\.?\b|\bVINCA\b|\bV\.?I\.?A\.?\b(?! )|perizia (?:di )?stim|stima (?:di|del|dell|degli) (?:valore|immobil|terren|are)|piano particellar|usi civici")),
    (5, _R(r"supporto (?:tecnico[^.]{0,30})?al (?:R\.?U\.?P|responsabile unico)|assistenza al r\.?u\.?p|incaric\w+ (?:professional\w+ )?(?:di |per )?(?:ingegner|architett|geometr|agronom|perit)|relazion\w+ (?:tecnic|paesaggist|agronomic|acustic)|"
              r"pratic\w+ (?:SCIA|antincend|VV|edil|sismic|GSE)|servizi\w* tecnic[oi] (?:di |per |e profess)")),
]


def _spec(regole, *testi):
    return [i for i, r in regole if any(r.search(t) for t in testi if t)]


def _soa(it, secondarie=False):
    """Specialità dei lavori impiantistici. Comanda la categoria prevalente: se è edile o stradale la gara non è di impianti
    (secondarie=True dà invece le categorie impiantistiche che quella gara chiede in più: lì serve un impiantista come partner)."""
    import garapronta as g
    if not it.get("cat"):
        return []
    imp = lambda c: SOA_IMPIANTI.get(c) is not None
    pv = g.prevalente(it)
    if imp(pv) == bool(secondarie):
        return []
    out = []
    for c in it["cat"]:
        if imp(c):
            v = SOA_IMPIANTI[c]
            out += list(v) if isinstance(v, tuple) else [v]
    return sorted(set(out))


def cerca_partner(it):
    """Specialità impiantistiche richieste come secondarie in una gara di lavori edili o stradali."""
    return [SPECIALITA[IMPIANTI][i] for i in _soa(it, True)] if (it.get("natura") or "").lower() == "lavori" else []


# formula dell'art. 50 copiata nei titoli: non dice nulla sull'oggetto
_FRASE_DI_LEGGE = _R(r"(?:ivi |anche )?(?:compres[ie]|inclus[ie]) i servizi di (?:ingegneria|architettura) e (?:ingegneria|architettura)(?: e (?:l.attivit[àa] di )?progettazione)?")
_CACHE = {}


def di(a, it):
    """(settore, [specialità]) di un lotto, oppure None se non è di questi due settori."""
    k = (a.get("id"), it.get("cig"), a.get("tipologia"), (it.get("descr") or "")[:40])
    if k not in _CACHE:
        _CACHE[k] = _di(a, it)
    return _CACHE[k]


# Frasi che bastano da sole: il lavoro è su un impianto, qualunque sia il luogo (piscina, caserma, cimitero, base navale) e il CPV scelto dall'ente
_IMP = r"(?:impiant\w+ (?:di |degli |dei )?(?:\w+ ){0,2}?(?:elettric|termic|termoidraul|idraulic|idric[oi]\b|antincend|elevator|tecnologic|climatizz|riscaldam|condizionam|videosorvegl|antintrus|illuminaz|pubblica illum|fotovolt|depuraz|sollevam)|" \
       r"ascensor|estintor|presidi antincend|caldai|central[ei] termic|videosorvegl|gruppi? elettrogen|cabin[ae] elettric|terzo responsabile)"
_NETTO_IMP = _R(r"(?:manutenz|conduz|riparaz|installaz|posa in opera|verific|revision|gestione)\w*.{0,90}?" + _IMP + r"|^.{0,40}" + _IMP + r".{0,60}?(?:manutenz|conduz|riparaz|installaz)")
_NETTO_TEC = _R(r"^.{0,140}?(?:direzione (?:dei )?lavori|coordinamento (?:della |per la )?sicurezza|progettazione (?:esecutiv|di fattibilit|definitiv)|collaudo (?:static|tecnic)|servizi\w* di ingegneria e architettura)")
# incarichi scritti in modo inequivocabile: valgono anche se nell'oggetto ci sono parole di altri settori (ambulatori, farmacia, nido)
_CERTO_TEC = _R(r"concors\w+ (?:internazional\w+ )?(?:di |per la )?(?:progettazione|idee)\b(?!.{0,60}(?:grafic|software|logo))|servizi\w* tecnic[oi] di (?:progettazione|direzione)|servizi\w* (?:tecnic\w+ )?(?:di|attinenti a?ll.?) ?(?:architettura e (?:l.)?ingegneria|ingegneria e (?:l.)?architettura)|"
                r"valutazione della sicurezza.{0,60}(?:pont[ei]|viadott|opere d.arte)|servizi\w* di collaudo (?:tecnic|static)|incarico professionale (?:di |per )(?:la )?(?:progettazione|direzione|collaudo)|(?:incarico|servizio) di (?:direzione (?:dei )?lavori|collaudo static)")
# oggetti che non sono mai impianti di edifici
_MAI_IMP = _R(r"veicol|autobus|automezz|autovettur|locomotor|locomotiv|convogli|rotabil|treni\b|tram\b|\bnav[ei]\b|natant|scafo|aeromobil|elicotter|ambulanz|emodialisi|risonanza|angiograf|ecograf|radiolog|elettromedical|"
               r"carrozz|ferroviari|trazione elettric|trattamento dei dati|\btagli\b|unit[àa] navali|software|licenz|emittent|isoradio|pubblicitari|fontan[ae]|acqua (?:potabile re|biosm)|doppstadt|centrifug|carrell|smaltimento|raccolta|global service (?:centro|educ)|disabil|natator|"
               r"materiale elettrico|sorveglianza armata|pattugli|vigilanza|bioessicc|centri natatori|gas medical")
_CONCESSIONE_ALTRO = _R(r"impianti? sportiv.{0,60}(?:gestione|concession)|(?:gestione|concession)\w*.{0,80}(?:impianti? sportiv|campo|stadio|bar\b|chiosco|cimiterial)")
_EDILE = _R(r"coperture?\b|manti|facciat|restauro|ristrutturaz|sismic|ampliament|nuova costruzione|costruzione|asfalt|ciclovia|ciclab|strad|viabilit|serramenti|intonac|demolizion|sorgent|\breti\b|acquedott|fognatur")


def _di(a, it):
    r = _regole(a, it)
    if r:
        return r
    if (a.get("tipologia") or "") != "RISULTATI" and (it.get("natura") or "").lower() == "servizi":
        t = _FRASE_DI_LEGGE.sub("", (it.get("descr") or "") + " · " + (a.get("titolo") or ""))
        if _CERTO_TEC.search(t) and not re.search(r"concession|finanza di progetto|project financing|partenariato|gestione (?:dei?|del)", t, re.I):
            return TECNICI, [SPECIALITA[TECNICI][i] for i in (_spec(_T_TEC, t) or [5])]
    nat = (it.get("natura") or "").lower()
    t = re.sub(r"[_\s]+", " ", _FRASE_DI_LEGGE.sub("", (it.get("descr") or "") + " · " + (a.get("titolo") or "")))
    if nat == "servizi" and _NETTO_TEC.search(t) and not _NO_TEC.search(t) and not re.search(r"concession|finanza di progetto|project financing|partenariato|gestione", t, re.I) \
            and not re.search(r"software|medic|social|rifiut", str(it.get("cpv") or ""), re.I):
        return TECNICI, [SPECIALITA[TECNICI][i] for i in (_spec(_T_TEC, t) or [5])]
    if _NETTO_IMP.search(t) and not _MAI_IMP.search(t) and not _CONCESSIONE_ALTRO.search(t) and not re.search(r"medic|sportiv|software|veicol", str(it.get("cpv") or ""), re.I):
        s = [SPECIALITA[IMPIANTI][i] for i in (_spec(_T_IMP, t) or [6])]
        if nat == "servizi":
            return IMPIANTI, s
        if nat == "forniture" and re.search(r"posa in opera|installazion|con posa|fornitura e posa", t, re.I) and a.get("tipologia") != "RISULTATI":
            return IMPIANTI, s
        if nat == "lavori" and not it.get("cat") and not _EDILE.search(t):       # indagini di lavori senza categoria SOA scritta
            return IMPIANTI, s
    return None


def _regole(a, it):
    nat = (it.get("natura") or "").lower()
    if nat == "lavori":
        s = _soa(it)
        return (IMPIANTI, [SPECIALITA[IMPIANTI][i] for i in s]) if s else None
    if nat != "servizi":
        return None
    cpv, t = str(it.get("cpv") or ""), re.sub(r"[_\s]+", " ", _FRASE_DI_LEGGE.sub("", (it.get("descr") or "") + " · " + (a.get("titolo") or "")))
    # il CPV è sbagliato quando l'oggetto è tutt'altro (rifiuti, percolato, poligoni di tiro, analisi di laboratorio)
    if re.search(r"raccolta[^.]{0,40}(?:trasporto|rifiuti)|percolato|del poligono di tiro in uso|campionamento ed analisi|suoli agricoli", t, re.I) and not re.search(r"progettazione (?:esecutiv|di fatt|definit)|direzione (?:dei )?lavori", t, re.I):
        return None
    if a.get("tipologia") in ("BANDI", "RISULTATI") or (a.get("tipologia") or "").startswith("INDAGINI"):
        if _CPV_TEC.search(cpv) and not re.search(r"software|informat|ferroviaria", cpv, re.I):
            # il CPV "ingegneria" a volte è messo su manutenzioni o consulenze che non c'entrano: comanda il testo se è netto
            s = _spec(_T_TEC, t)
            if s or not (_NO_TEC.search(t) or (_spec(_T_IMP, t) and re.search(r"manutenz|conduzion", t, re.I))):
                return TECNICI, [SPECIALITA[TECNICI][i] for i in (s or _spec(_T_TEC, cpv) or [5])]
        elif _CPV_TEC_GENERICI.search(cpv):
            s = _spec(_T_TEC[:4], t)
            if s and not _NO_TEC.search(t):
                return TECNICI, [SPECIALITA[TECNICI][i] for i in s]
        if _NO_IMP.search(cpv):
            return None
        s = _spec(_CPV_IMP, cpv)
        if s:
            if _NO_IMP.search(t) and not _spec(_T_IMP, t):
                return None
            return IMPIANTI, [SPECIALITA[IMPIANTI][i] for i in sorted(set(s) | set(_spec(_T_IMP, t)))]
        if _CPV_IMP_GENERICI.search(cpv):
            s = _spec(_T_IMP, t)
            if s and not _NO_IMP.search(t):
                return IMPIANTI, [SPECIALITA[IMPIANTI][i] for i in s]
            return None
        # CPV vicino ma non in elenco ("Impianti a media tensione", "Gestione di un depuratore"): decide il testo, con le regole severe
        if re.search(r"manutenz|impiant|install|depurator|attrezzature video|accessi", cpv, re.I):
            return _dal_testo(t, solo_impianti=True)
        return None
    return _dal_testo(t)          # affidamenti diretti, elenchi, preinformazioni: solo testo


def _dal_testo(t, solo_impianti=False):
    s = _spec(_T_TEC, t)
    if s and not solo_impianti and not _NO_TEC.search(t):
        # "manutenzione impianti ... direzione lavori" resta tecnico; "manutenzione programmata estintori e rilievo" no
        if not (s == [3] and re.search(r"manutenz|ril[ie]v\w* (?:presenze|fumi|velocit)|rilievi (?:fonometric|fitosanit)", t, re.I)):
            return TECNICI, [SPECIALITA[TECNICI][i] for i in s]
    s = _spec(_T_IMP, t)
    if s and _AZIONE_IMP.search(t) and not _NO_IMP.search(t):
        return IMPIANTI, [SPECIALITA[IMPIANTI][i] for i in s]
    return None


# ---------------------------------------------------------------- zona
MACRO = {"ITC": ["Piemonte", "Valle d'Aosta", "Liguria", "Lombardia"], "ITH": ["Trentino-Alto Adige", "Veneto", "Friuli-Venezia Giulia", "Emilia-Romagna"],
         "ITI": ["Toscana", "Umbria", "Marche", "Lazio"], "ITF": ["Abruzzo", "Molise", "Campania", "Puglia", "Basilicata", "Calabria"], "ITG": ["Sicilia", "Sardegna"]}


def regioni_di(a, it):
    """Regioni di un lotto: dal luogo dichiarato, altrimenti dall'ente (comune o provincia)."""
    import garapronta as g
    # enti nazionali: come luogo scrivono la loro sede (Anas: Roma), ma il lotto dice "... della Regione Sicilia"
    if re.search(r"\b(anas|rete ferroviaria|rfi|consip|invitalia|attrazione|demanio|autostrade|poste|italferr|terna|enav)\b", a.get("ente") or "", re.I):
        t = g._norm(it.get("descr") or "")
        dette = [x for l in MACRO.values() for x in l if re.search(r"\b" + g._norm(x).replace(" ", r"\W*") + r"\b", t)]
        if dette:
            return dette
    r = g.regione(it)
    if r:
        return [r]
    n = str(it.get("nuts") or "")
    if n[:3] in MACRO:
        return MACRO[n[:3]]
    ente = g._norm(a.get("ente") or "")
    m = re.match(r"(?:COMUNE|CITTA|PROVINCIA|LIBERO CONSORZIO COMUNALE|AMMINISTRAZIONE PROVINCIALE) (?:DI |DE |DEL |DELL |DELLA )?(.+)$", ente)
    for x in ((m[1],) if m else ()) + ((g.ente_anac(a.get("ente")) or {}).get("prov") or "",):
        if x and g._norm(x) in g._COMUNI:
            return [g._COMUNI[g._norm(x)]]
    return []


# ---------------------------------------------------------------- fine del contratto scritta dall'ente
_MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
_A = r"(20[23]\d)"


def fine_contratto(t, pubblicato):
    """Ultimo giorno del periodo SCRITTO dall'ente nell'oggetto ("anno 2026", "triennio 2024-2026", "fino al 30/06/2027").
    Restituisce AAAA-MM-GG oppure None: niente stime."""
    t = re.sub(r"\s+", " ", t or "").lower()
    out = []
    for m in re.finditer(r"(?:fino al|sino al|\bal|scadenza(?: il)?|entro il)\s*:?\s*(\d{1,2})[./-](\d{1,2})[./-](?:" + _A + r"|(2\d))\b", t):
        try:
            import datetime
            out.append(str(datetime.date(int(m[3] or "20" + m[4]), int(m[2]), int(m[1]))))
        except ValueError:
            pass
    for m in re.finditer(r"(?:fino al|sino al|\bal)\s+(\d{1,2})°? (" + "|".join(_MESI) + r") " + _A, t):
        out.append(f"{m[3]}-{_MESI.index(m[2]) + 1:02d}-{min(int(m[1]), 28 if m[2] == 'febbraio' else 31):02d}")
    if not out:
        cue = r"(?:ann[oiu]\w*|annualit[àa]|biennio|triennio|quadriennio|quinquennio|periodo|esercizi\w*|gestione|manutenzione)\s*(?:di \w+\s*)?[:\-–(]?\s*"
        for m in re.finditer(cue + r"(20[23]\d(?:\s*[-–/,e ]+\s*(?:20[23]\d|2\d(?![\d/])))*)", t):
            anni = [int(x) if len(x) == 4 else 2000 + int(x) for x in re.findall(r"\d+", m[1])]
            if re.search(r"stagion|/2\d\b", t[max(0, m.start() - 30):m.end()]):
                return None              # stagione termica: finisce in primavera, il mese non è scritto
            out.append(f"{max(anni)}-12-31")
    fine = max(out) if out else None
    p = (pubblicato or "").replace("/", "-")
    return fine if fine and p <= fine <= str(int(p[:4] or 2026) + 10) else None


# ---------------------------------------------------------------- "ID opere" (le categorie dei servizi tecnici, DM 17/06/2016)
ID_OPERE = {"E": "Edilizia", "S": "Strutture", "IA": "Impianti", "IB": "Impianti industriali", "V": "Strade e ferrovie", "D": "Idraulica",
            "P": "Paesaggio e agricoltura", "T": "Informatica e telecomunicazioni", "U": "Urbanistica"}


def id_opere(docs):
    """ID opere richiesti nei documenti che regolano la gara: {"E.20": quante volte}. Solo se il testo parla davvero di classi e categorie."""
    import collections
    c = collections.Counter()
    for d in docs:
        x = d.get("testo") or ""
        if d.get("tipo") in ("bando", "disciplinare", "lettera_invito", "avviso", "capitolato", None, "altro") and re.search(r"ID\.? ?(?:delle )?opere|classi e categorie|17 giugno 2016|Z-1", x, re.I):
            for p, n in re.findall(r"(?<![\w.])(IA|IB|E|S|V|D|P|T|U)\s?\.\s?(\d\d)(?![\d.]|\w)", x):
                if int(n) <= {"E": 22, "S": 6, "IA": 4, "IB": 12, "V": 3, "D": 5, "P": 6, "T": 3, "U": 3}[p]:
                    c[f"{p}.{n}"] += 1
    return dict(c) if len(c) <= 12 else {}


_DUR = _R(r"durata (?:complessiva |massima |contrattuale )?(?:del |dell.|della |di )?(?:serviz\w+|appalto|contratto|incaric\w+|accordo quadro|concessione|affidamento|gestione)?[^.;]{0,60}?(?:di|pari a|è|:|in|fissata in|stabilita in)\s*(?:n\.? ?)?"
          r"(\d{1,4})\s*(?:\([^)]{2,30}\)\s*)?(giorni|mesi|anni|anno|mese)")


def durata(docs):
    """Durata del contratto scritta nei documenti, solo se tutti quelli che la scrivono dicono lo stesso."""
    v = {}
    for d in docs:
        if d.get("tipo") in ("bando", "disciplinare", "lettera_invito", "avviso", "capitolato"):
            for m in _DUR.finditer(re.sub(r"\s+", " ", d.get("testo") or "")):
                if not re.search(r"offert|garanz|validit|sospens|proroga|rinnov|opzion", m[0], re.I):
                    n, u = int(m[1]), m[2].lower()
                    v[n * {"g": 1, "m": 30, "a": 365}[u[0]]] = f"{n} {u}"
    return next(iter(v.values())) if len(v) == 1 and next(iter(v)) >= 20 else None
