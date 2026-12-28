"""Compila la DOMANDA DI PARTECIPAZIONE del modello nazionale (bando tipo ANAC), usata da molti enti con piccole differenze
(Comune di Fondi, CUC Valfino per Castilenti, Consorzio di Bonifica Lazio Sud, INAF, Rai...). Regole scritte una volta sola: ogni punto si trova
dal suo testo, non dalla posizione, così lo stesso programma vale per le varianti dei diversi enti.

Colori:  BLU = dato dell'archivio dell'impresa o scelta fatta dal titolare (casella ☒);
         GIALLO = lo decide o lo scrive il titolare (non scelto ancora, o dato che non abbiamo);
         barrato = l'alternativa che il titolare NON ha scelto.
Mai scritti da noi: prezzi, data e firma, dichiarazioni sui motivi di esclusione. Le sezioni dei casi particolari (raggruppamenti, consorzi,
reti, avvalimento, self cleaning, concordato, sequestro) per l'impresa che partecipa da sola restano come sono.

Uso: modello_nazionale.py MODULO.docx USCITA.docx [scelte.json]     (senza scelte: quelle di prova)
     modello_nazionale.py prova                                   (rifà i due moduli veri tenuti come prova)"""
import copy, json, re, sys
import docx
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

BLU = "1F4FD8"
VUOTO = re.compile(r"(?:[._]{3,}|…)[._…]*")
T = lambda e: "".join(t.text or "" for t in e.iter(qn("w:t")))
N = lambda s: re.sub(r"\s+", " ", s.replace("’", "'")).strip()
CASI = re.compile(r"raggruppament|consorzi|mandat|capogruppo|\bRTI\b|\bGEIE\b|\bret[ei]\b|retist|avval|ausiliari|concordato|self.?cleaning|"
                  r"sequestr|confisca|provvedimento|concorrere per le seguenti imprese|pi[ùu] di una forma|transfrontalier|non residenti", re.I)

# le scelte che fa il titolare nella pagina (None = "decido dopo": resta giallo). Queste sono quelle della ditta di prova.
SCELTE_PROVA = {"forma": "singolo", "lotto": None, "piu_forme": False, "ausiliaria_di_altri": False, "subappalto_pmi": "20", "sopralluogo": {"da": "Ufficio tecnico del Comune", "il": "12/01/2027"},
                "riduzioni": ["30", "50"], "garanzia": {"forma": "fideiussione", "verifica": "www.assicurazione-esempio.example"}, "bollo": "ricevuta", "ccnl": "disciplinare",
                "l68": True, "ia_offerta": False, "ia_esecuzione": False, "white_list": "iscritto", "titolare_effettivo": 1, "luogo": "Avezzano", "data": None}


class Domanda:
    def __init__(self, file):
        self.d = docx.Document(file)
        self.P = [p for p in self.d.element.body.iter(qn("w:p"))]
        self.rap, self.lasciati, self.saltati = [], {}, set()          # resoconto: (esito, punto, cosa)
        # quello che sta dopo il titolo sui professionisti (seconda dichiarazione sull'intelligenza artificiale) non riguarda l'impresa
        self.fine = next((i for i, p in enumerate(self.P) if re.search(r"servizi di natura intellettuale resi da professionista", T(p))), len(self.P))
        self.istr = next((i for i, p in enumerate(self.P) if N(T(p)).startswith("ISTRUZIONI PER L'IDENTIFICAZIONE")), len(self.P))

    # ---------------------------------------------------------------- ricerca
    def trova(self, rx, quale=0, da=0, a=None, punto=""):
        """Paragrafo il cui testo combacia con rx. Se non c'è (variante dell'ente) lo scrive nel resoconto e torna None: non si ferma e non indovina."""
        a = self.istr if a is None else a
        M = [p for p in self.P[da:a] if re.search(rx, N(T(p)), re.I)]
        if len(M) <= quale:
            self.rap.append(("assente", punto or rx[:50], "il modulo di questo ente non ha questo punto"))
            return None
        return M[quale]

    def indice(self, p):
        return self.P.index(p)

    # ---------------------------------------------------------------- scrittura
    @staticmethod
    def _pr(r):
        pr = r.find(qn("w:rPr"))
        if pr is None:
            pr = OxmlElement("w:rPr"); r.insert(0, pr)
        return pr

    def _colora(self, r, blu=False, giallo=False, barra=False):
        run = docx.text.run.Run(r, None)
        if blu:
            run.font.color.rgb = docx.shared.RGBColor.from_string(BLU)
        if giallo:
            run.font.highlight_color = docx.enum.text.WD_COLOR_INDEX.YELLOW
        if barra:
            run.font.strike = True

    def scrivi(self, p, a, b, valore, giallo=False):
        """Mette `valore` al posto dei caratteri a..b del paragrafo, anche se lo spazio è spezzato in più pezzi."""
        pos, fatto = 0, False
        for r in list(p.iter(qn("w:r"))):
            for t in r.findall(qn("w:t")):
                s, i, j = t.text or "", pos, pos + len(t.text or "")
                pos = j
                if j <= a or i >= b:
                    continue
                prima, dopo = s[:max(a - i, 0)], s[b - i:] if b < j else ""
                if fatto:
                    t.text = prima + dopo
                    continue
                fatto = True
                for testo, mio in ((prima, 0), (valore, 1), (dopo, 0)):
                    if not testo:
                        continue
                    x = copy.deepcopy(r)
                    for altro in x.findall(qn("w:t"))[1:]:
                        x.remove(altro)
                    y = x.find(qn("w:t")); y.text = testo; y.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                    if mio:
                        self._colora(x, blu=not giallo, giallo=giallo)
                        docx.text.run.Run(x, None).font.underline = False
                    r.addprevious(x)
                t.text = ""
        return fatto

    def spazio(self, p, valore, punto, perche="lo scrive il titolare"):
        """Il prossimo spazio vuoto del paragrafo, da sinistra. valore None = resta al titolare, in giallo."""
        if p is None:
            return
        G, n = list(VUOTO.finditer(T(p))), self.lasciati.get(id(p), 0) + 1
        if len(G) < n:
            # il modulo non ha lo spazio (Fondi: «Il/La sottoscritto/a» senza puntini): si scrive in coda
            if valore is not None and not G:
                self.coda(p, valore, punto)
            return
        m = G[n - 1]
        self.scrivi(p, m.start(), m.end(), valore if valore is not None else m[0], giallo=valore is None)
        if valore is None:
            self.lasciati[id(p)] = n
        self.rap.append(("blu" if valore is not None else "giallo", punto, valore or perche))

    def salta(self, *P):
        """Paragrafi i cui spazi non vanno riempiti (alternative non scelte): il controllo finale non li conta come dimenticati."""
        self.saltati.update(id(p) for p in P if p is not None)

    def coda(self, p, valore, punto):
        r = OxmlElement("w:r"); t = OxmlElement("w:t"); t.text = " " + valore; t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve"); r.append(t)
        # stesso carattere del testo del paragrafo (non quello di un richiamo di nota, che è piccolo e in alto)
        modello = next((x.find(qn("w:rPr")) for x in p.iter(qn("w:r")) if x.find(qn("w:t")) is not None and x.find(qn("w:rPr")) is not None
                        and x.find(qn("w:rPr")).find(qn("w:vertAlign")) is None and x.find(qn("w:rPr")).find(qn("w:rStyle")) is None), None)
        if modello is not None:
            r.insert(0, copy.deepcopy(modello))
        p.append(r); self._colora(r, blu=True)
        self.rap.append(("blu", punto, valore))

    def segna(self, p, punto):
        """☒ blu davanti al paragrafo scelto (o al posto del quadratino vuoto, se c'è)."""
        if p is None:
            return
        s = T(p)
        m = re.match(r"\s*[□☐]", s)
        if m:
            self.scrivi(p, m.end() - 1, m.end(), "☒")
        else:
            r = OxmlElement("w:r"); t = OxmlElement("w:t"); t.text = "☒ "; t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve"); r.append(t)
            primo = p.find(qn("w:r"))
            if primo is None:
                p.append(r)
            else:
                primo.addprevious(r)
            self._colora(r, blu=True); docx.text.run.Run(r, None).font.bold = True
        self.rap.append(("scelta", punto, N(s)[:70]))

    def barra(self, p):
        self.salta(p)
        if p is not None:
            for r in p.iter(qn("w:r")):
                self._colora(r, barra=True)

    def giallo(self, p, punto, perche="lo decide il titolare"):
        if p is None:
            return
        for r in p.iter(qn("w:r")):
            self._colora(r, giallo=True)
        self.rap.append(("giallo", punto, perche))

    def alternativa(self, punto, scelta, rx_si, rx_no, **dove):
        """Due frasi in alternativa. scelta True = vale la prima, False = la seconda, None = il titolare non ha ancora deciso (gialle tutte e due)."""
        a, b = self.trova(rx_si, punto=punto, **dove), self.trova(rx_no, punto=punto + " (alternativa)", **dove)
        if scelta is None:
            self.giallo(a, punto); self.barra(None)
            if b is not None:
                for r in b.iter(qn("w:r")):
                    self._colora(r, giallo=True)
            return a, b
        self.segna(a if scelta else b, punto); self.barra(b if scelta else a)
        return a, b

    def riga(self, etichetta, valore, punto):
        for t in self.d.tables:
            for row in t.rows:
                c = row.cells
                if len(c) >= 2 and c[0]._tc is not c[1]._tc and re.match(etichetta, N(c[0].text), re.I) and not c[1].text.strip():
                    r = c[1].paragraphs[0].add_run(valore if valore is not None else "da scrivere")
                    self._colora(r._r, blu=valore is not None, giallo=valore is None)
                    self.rap.append(("blu" if valore is not None else "giallo", punto, valore or "lo scrive il titolare"))
                    return
        self.rap.append(("assente", punto, "riga non presente in questo modulo"))


def compila(sorgente, uscita, D, S):
    if S.get("forma") != "singolo":
        raise SystemExit("Queste regole valgono per l'impresa che partecipa da sola: raggruppamenti e consorzi li prepara una persona.")
    a = D["azienda"]
    p = next(x for x in D["persone"] if {"titolare", "legale rappresentante", "procuratore"} & set(x["ruoli"]))
    m = Domanda(sorgente)
    g = lambda s: "/".join(reversed(s.split("-")))

    # 1. chi partecipa
    m.riga(r"denominazione", a["nome"], "Denominazione")
    m.riga(r"tipologia societaria", a["forma"], "Tipologia societaria")
    m.riga(r"partita iva", a["piva"] if a["piva"] == a["cf"] else f"{a['piva']} / {a['cf']}", "Partita IVA / codice fiscale")
    m.riga(r"forma di partecipazione", "Operatore economico singolo", "Forma di partecipazione")
    if any(re.match(r"lotto", N(r.cells[0].text), re.I) for t in m.d.tables for r in t.rows):
        m.riga(r"lotto", S.get("lotto"), "Lotto a cui si partecipa")
    m.spazio(m.trova(r"^Il/La sottoscritto/a", punto="Chi firma"), p["nome"], "Chi firma")
    if "procuratore" in p["ruoli"] and "legale rappresentante" not in p["ruoli"]:
        for x in m.P:
            if re.match(r"[□☐]\s*Procuratore", N(T(x))):
                m.giallo(x, "Qualifica di chi firma", "procuratore: firma disgiunta o congiunta? lo sceglie il titolare e allega la procura")
    else:
        m.segna(m.trova(r"^[□☐]\s*Legale Rappresentante", punto="Qualifica di chi firma"), "Qualifica di chi firma")
    m.segna(m.trova(r"^operatore singolo$", punto="Partecipa come operatore singolo"), "Partecipa come operatore singolo")

    # 2. una sola forma di partecipazione, nessun prestito di requisiti ad altri
    m.alternativa("Non partecipa in più forme", None if S.get("piu_forme") is None else not S["piu_forme"],
                  r"DICHIARA di non partecipare alla medesima gara contemporaneamente in forme diverse", r"DICHIARA di partecipare in pi[ùu] di una forma")
    m.alternativa("Non ha prestato requisiti ad altri concorrenti", None if S.get("ausiliaria_di_altri") is None else not S["ausiliaria_di_altri"],
                  r"^(?:▪ )?di non avere prestato risorse, in qualit[àa] di impresa ausiliaria", r"^(?:▪ )?di avere prestato risorse, in qualit[àa] di impresa ausiliaria")

    # 3. subappalto alle piccole e medie imprese
    s = S.get("subappalto_pmi", "no")
    if s != "no":
        x, y = m.alternativa("Subappalto: quota alle piccole e medie imprese", None if s is None else s == "20",
                             r"SI IMPEGNA in caso di ricorso al subappalto, a subappaltare alle piccole e medie imprese", r"DICHIARA, in caso di ricorso al subappalto, di subappaltare alle piccole e medie imprese")
        if s not in (None, "20") and y is not None:
            m.spazio(y, str(s), "Quota di subappalto alle piccole e medie imprese")
            m.spazio(y, S.get("subappalto_motivo"), "Subappalto: perché meno del 20% alle piccole e medie imprese", "il motivo lo scrive il titolare")

    # 4. elenco della Prefettura (white list), quando il modulo lo chiede
    wl = [x for x in m.P if re.match(r"[□☐]\s*DICHIARA di (?:essere iscritto|aver presentato la domanda|non essere iscritto) ", N(T(x)))]
    if wl:
        k = {"iscritto": 0, "domanda": 1, "no": 2}.get(S.get("white_list"))
        if k is None or len(wl) != 3:
            for x in wl:
                m.giallo(x, "Elenco della Prefettura (white list)")
        else:
            m.segna(wl[k], "Elenco della Prefettura (white list)"); m.salta(*[x for x in wl if x is not wl[k]])
            w = D.get("white_list") or {}
            if k in (0, 1) and VUOTO.search(T(wl[k])):
                m.spazio(wl[k], w.get("ente"), "Prefettura della white list")

    # 5. sopralluogo, garanzia, bollo
    sop, x = S.get("sopralluogo", False), m.trova(r"DICHIARA di aver preso visione dei luoghi come da certificato", punto="Sopralluogo")
    if sop is not False and x is not None:
        m.spazio(x, sop and sop.get("da"), "Sopralluogo: chi ha rilasciato il certificato")
        m.spazio(x, sop and sop.get("il"), "Sopralluogo: data")
    elif x is not None:
        m.salta(x)                                       # sopralluogo non richiesto o non fatto: la frase resta com'è
    rid = S.get("riduzioni")
    if rid and {"30", "50"} <= set(rid):
        # nota del modello: la riduzione del 50% (piccole e medie imprese) non si somma a quella del 30% (qualità). Vale la più alta.
        rid = [x for x in rid if x != "30"]
        m.rap.append(("scelta", "Riduzione della garanzia", "30% e 50% non si sommano: resta segnata solo quella del 50%"))
    riga10 = None
    for perc, rx in (("30", r"^30% per il possesso della certificazione del sistema di qualit"), ("50", r"^50% ?in quanto qualificabile come micro"), ("10", r"^10% per aver presentato una fideiussione")):
        x = m.trova(rx, punto=f"Riduzione della garanzia del {perc}%")
        riga10 = x if perc == "10" else riga10
        if rid is None:
            m.giallo(x, f"Riduzione della garanzia del {perc}%")
        elif perc in rid:
            m.segna(x, f"Riduzione della garanzia del {perc}%")
    gar, x = S.get("garanzia"), m.trova(r"DICHIARA che la (?:cauzione|garanzia) [èe] stata costituita nella forma di", punto="Forma della garanzia")
    m.spazio(x, gar and gar.get("forma"), "Forma della garanzia")
    x = m.trova(r"solo nel caso in cui la garanzia sia rilasciata nella forma di fideiussione\) indica il seguente", punto="Dove si verifica la fideiussione")
    if x is not None and (gar is None or gar.get("forma") == "fideiussione"):
        m.spazio(x, gar and gar.get("verifica"), "Sito o PEC per verificare la fideiussione")
        if gar:
            m.salta(x)                                   # sito, PEC o piattaforma: ne basta uno
    elif x is not None:
        m.salta(x)
    x = m.trova(r"solo nel caso in cui la garanzia sia rilasciata tramite bonifico", punto="Restituzione della garanzia versata con bonifico")
    if gar and gar.get("forma") == "fideiussione":
        m.salta(x)
    else:
        m.giallo(x, "Conto per la restituzione della garanzia", "il conto corrente lo scrive solo il titolare")
    if rid is not None and "10" not in rid:
        m.salta(riga10)
    elif rid is not None and riga10 is not None and VUOTO.search(T(riga10)):
        m.spazio(riga10, gar and gar.get("verifica"), "Indirizzo dove si verifica la fideiussione digitale")
    x = m.trova(r"^(?:▪ )?ALLEGA la ricevuta di pagamento elettronico dell'imposta di bollo", punto="Imposta di bollo")
    if S.get("bollo") is None:
        m.giallo(x, "Imposta di bollo", "ricevuta del pagamento o numero della marca: lo dice il titolare")
    elif S["bollo"] != "ricevuta":
        m.spazio(x, S["bollo"], "Numero della marca da bollo")
    else:
        m.rap.append(("scelta", "Imposta di bollo", "si allega la ricevuta del pagamento: nessun numero da scrivere")); m.salta(x)

    # 6. lavoro: contratto applicato, numero di dipendenti e la fascia che ne segue
    cc = S.get("ccnl")
    x, y = m.alternativa("Contratto di lavoro applicato", None if cc is None else cc == "disciplinare",
                         r"^applicare al personale impiegato nell'esecuzione del contratto per tutta la sua durata il CCNL indicato nel Disciplinare",
                         r"^(?:▪ )?applicare al personale impiegato nell'esecuzione del contratto per tutta la sua durata il seguente CCNL")
    if cc == "proprio" and y is not None:
        m.spazio(y, a.get("ccnl"), "Contratto di lavoro dell'impresa")
        m.spazio(y, S.get("ccnl_codice"), "Codice del contratto di lavoro", "il codice alfanumerico CNEL lo scrive il titolare")
    n = a.get("dipendenti")
    m.spazio(m.trova(r"DICHIARA di avere, alla data di presentazione della domanda, un numero di dipendenti", punto="Numero di dipendenti"), str(n) if n is not None else None, "Numero di dipendenti")
    o1, o2, o3 = (m.trova(r"Opzione %d:" % k, punto=f"Fascia dei dipendenti, opzione {k}") for k in (1, 2, 3))
    if n is not None and None not in (o1, o2):
        i1, i2 = m.indice(o1), m.indice(o2)
        i3 = m.indice(o3) if o3 is not None else next((i for i in range(i2 + 1, len(m.P)) if re.search(r"intelligenza artificiale|^Dichiara$", N(T(m.P[i])))), i2 + 6)
        mia = 3 if n < 15 else 2 if n <= 50 else 1
        for k, (da, fino) in {1: (i1, i2), 2: (i2, i3), 3: (i3, i3 + 1)}.items():
            if o3 is None and k == 3:
                continue
            if k == mia:
                m.segna(m.P[da], "Fascia dei dipendenti")
                for x in m.P[da + 1:fino]:
                    if re.search(r"aver assolto agli obblighi di cui alla legge n\. 68/1999", T(x)):
                        if S.get("l68") is None:
                            m.giallo(x, "Obblighi sul lavoro delle persone con disabilità (legge 68/1999)")
                        else:
                            m.rap.append(("scelta", "Legge 68/1999", "obblighi assolti: confermato dal titolare"))
            else:
                for x in m.P[da:fino]:
                    if not re.match(r"o, in alternativa", N(T(x))):
                        m.barra(x)
        if o3 is None and mia == 3:
            m.rap.append(("giallo", "Meno di 15 dipendenti", "questo modulo non ha la casella: le due fasce da 15 in su sono barrate"))

    # 7. intelligenza artificiale (solo la parte delle imprese)
    q = m.fine
    for punto, scelta, no, si in (("Intelligenza artificiale nell'offerta", S.get("ia_offerta"), r"^non si [èe] avvalso di sistemi di intelligenza artificiale", r"^si [èe] avvalso di sistemi di intelligenza artificiale"),
                                  ("Intelligenza artificiale nei lavori", S.get("ia_esecuzione"), r"^non si avvarr[àa] di sistemi di intelligenza artificiale", r"^si avvarr[àa] di sistemi di intelligenza artificiale")):
        m.alternativa(punto, None if scelta is None else not scelta, no, si, a=q)

    # 8. domicilio digitale, titolare effettivo, luogo e data
    m.spazio(m.trova(r"DICHIARA che il proprio domicilio digitale presente negli indici", punto="Domicilio digitale (PEC)"), a["pec"], "Domicilio digitale (PEC)")
    m.salta(m.trova(r"DICHIARA di non essere presente negli indici", punto=""))
    te = m.trova(r"^per l'operatore economico", punto="Titolare effettivo: impresa")
    if te is not None:
        m.spazio(te, a["nome"], "Titolare effettivo: impresa")
        ops = [m.trova(rx, punto="Titolare effettivo, opzione %d" % (k + 1)) for k, rx in enumerate((r"^di essere l'unico titolare effettivo", r"^di essere titolare effettivo dell'impresa unitamente",
                                                                                                      r"^di non essere il titolare effettivo", r"^che non esiste un titolare effettivo"))]
        k = S.get("titolare_effettivo")
        if k == 1:
            m.segna(ops[0], "Titolare effettivo: chi firma è l'unico")
        else:
            for x in ops:
                m.giallo(x, "Titolare effettivo", "lo indica il titolare, con i dati e i documenti delle altre persone")
    for x in m.P[:m.istr]:
        s = N(T(x))
        if re.fullmatch(r"(?:[._]{3,}|…)[._… ]*,? ?l[iì],? *(?:[._]{3,}|…)?[._… ]*", s):
            m.spazio(x, S.get("luogo"), "Luogo")
            m.spazio(x, S.get("data"), "Data", "si mette il giorno della firma")

    # 9. tutto quello che resta vuoto va spiegato: o non riguarda chi partecipa da solo, o dipende dal disciplinare (lo guarda una persona),
    #    o è la firma digitale. Quello che non rientra in nessun caso esce come "resta": deve essere zero.
    GARA = re.compile(r"\[[^\]]*indicare|eventuale|se present|se richiest|solo se previst|Criteri Ambientali|Codice di comportamento|patto d.integrit|documentazione relativa a|"
                      r"rischi specifici|occupazione giovanile|accordo di collaborazione", re.I)
    segnato = lambda x, tag: any(r.find(qn("w:rPr")) is not None and r.find(qn("w:rPr")).find(qn(tag)) is not None for r in x.iter(qn("w:r")))
    prec = ""
    for i, x in enumerate(m.P[:m.istr]):
        s = T(x)
        testo = N(VUOTO.sub("", s))
        if id(x) not in m.saltati and not segnato(x, "w:strike") and not segnato(x, "w:highlight"):
            rif = s if len(testo) > 3 else prec          # una riga di soli puntini vale per la frase che la precede
            for v in VUOTO.finditer(s):
                if re.match(r"Firma|Legale rappresentante", N(prec)) and len(testo) <= 3:
                    m.rap.append(("firma", "Firma", "firma digitale del legale rappresentante: non si scrive"))
                elif CASI.search(rif) or i >= q:
                    m.rap.append(("non riguarda", N(rif)[:70], ""))
                elif GARA.search(rif):
                    for r in x.iter(qn("w:r")):
                        m._colora(r, giallo=True)
                    m.rap.append(("disciplinare", N(rif)[:90], "dipende da cosa chiede questa gara: lo controlla una persona sul disciplinare"))
                    break
                else:
                    m.rap.append(("resta", N(s[max(0, v.start() - 60):v.start()])[-60:], N(rif)[:60]))
        if len(testo) > 3:
            prec = s
    m.d.save(uscita)
    return m.rap


if __name__ == "__main__":
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
    import archivio
    if sys.argv[1] == "prova":
        # i due moduli veri tenuti come prova (Comune di Fondi e CUC Valfino per Castilenti): niente deve restare senza spiegazione
        qui = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "prova-busta", "moduli", "nazionale")
        for n in ("fondi", "castilenti"):
            R = compila(os.path.join(qui, n + ".docx"), f"/tmp/nazionale_{n}.docx", archivio.ESEMPIO, SCELTE_PROVA)
            c = {k: sum(1 for r in R if r[0] == k) for k in ("blu", "scelta", "giallo", "disciplinare", "non riguarda", "resta")}
            print(n, c)
            assert c["resta"] == 0 and c["blu"] >= 12 and c["scelta"] >= 14, R
        sys.exit(0)
    S = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else SCELTE_PROVA
    R = compila(sys.argv[1], sys.argv[2], archivio.ESEMPIO, S)
    json.dump(R, open(sys.argv[2] + ".json", "w"), ensure_ascii=False, indent=1)
    from collections import Counter
    print(dict(Counter(r[0] for r in R)))
