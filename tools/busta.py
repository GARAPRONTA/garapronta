"""Compila i moduli Word ORIGINALI di una gara con i dati di un'impresa (prova del 27/12/2026).

Regole:
- si scrive solo nei campi del modulo, senza toccare il testo dell'ente;
- BLU = dato preso dal profilo dell'impresa; GIALLO = lo conferma, lo decide o lo procura l'impresa (dichiarazioni sui requisiti generali,
  conflitto di interessi, sopralluogo, garanzia, pagamenti, prezzi, data e firma): non si spunta e non si inventa mai;
- ogni campo si cerca per il suo testo: se il testo non c'è, o c'è due volte, il programma si ferma (niente dati nella riga sbagliata).
"""
import copy, re
import docx
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
BLU, UFFICIO = "1F4FD8", []


class Modulo:
    def __init__(self, file):
        self.file, self.d = file, docx.Document(file)
        self.fatti, self.gialli = [], []

    # ------------------------------------------------------------ ricerca
    def _par(self, testo, dentro=None):
        P = [p for p in (dentro if dentro is not None else self.d.element.body).iter(qn("w:p")) if testo in self._t(p)]
        if len(P) != 1:
            raise SystemExit(f"{self.file}: «{testo}» trovato {len(P)} volte")
        return P[0]

    @staticmethod
    def _t(el):
        return "".join(t.text or "" for t in el.iter(qn("w:t")))

    def _riga(self, etichetta, tab=None):
        R = [r for i, t in enumerate(self.d.tables) if tab in (None, i) for r in t.rows if r.cells[0].text.strip().startswith(etichetta)]
        if len(R) != 1:
            raise SystemExit(f"{self.file}: riga «{etichetta}» trovata {len(R)} volte")
        return R[0]

    # ------------------------------------------------------------ scrittura
    @staticmethod
    def _stile(r, colore=None, giallo=False):
        pr = r.find(qn("w:rPr"))
        if pr is None:
            pr = OxmlElement("w:rPr"); r.insert(0, pr)
        for tag in ("w:color", "w:highlight"):
            v = pr.find(qn(tag))
            if v is not None and ((tag == "w:color" and colore) or (tag == "w:highlight" and giallo)):
                pr.remove(v)
        run = docx.text.run.Run(r, None)
        if colore:
            run.font.color.rgb = docx.shared.RGBColor.from_string(colore)
        if giallo:
            run.font.highlight_color = docx.enum.text.WD_COLOR_INDEX.YELLOW

    def cella(self, c, testo, giallo=False, corpo=None):
        p = c.paragraphs[0]
        r = p.add_run(testo)
        self._stile(r._r, None if giallo else BLU, giallo)
        if corpo:
            r.font.size = docx.shared.Pt(corpo)
        (self.gialli if giallo else self.fatti).append(testo)

    def campo(self, etichetta, valore, tab=None, col=1, giallo=False):
        c = self._riga(etichetta, tab).cells[col]
        if c.text.strip():
            raise SystemExit(f"{self.file}: «{etichetta}» non è vuoto: {c.text!r}")
        self.cella(c, valore, giallo)

    def spazio(self, par, n, valore=None, dentro=None):
        """n-esimo spazio ____ del paragrafo: valore = lo scrive, None = lo evidenzia in giallo."""
        p, k = self._par(par, dentro) if isinstance(par, str) else par, 0
        for r in list(p.iter(qn("w:r"))):
            t = r.find(qn("w:t"))
            if t is None or "____" not in (t.text or ""):
                continue
            for m in re.finditer(r"_{4,}", t.text):
                k += 1
                if k == n:
                    prima, dopo = t.text[:m.start()], t.text[m.end():]
                    nuovi = []
                    for s, tipo in ((prima, 0), (valore if valore is not None else m[0], 1), (dopo, 0)):
                        if not s:
                            continue
                        x = copy.deepcopy(r)
                        x.find(qn("w:t")).text = s
                        x.find(qn("w:t")).set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                        if tipo:
                            self._stile(x, BLU if valore is not None else None, valore is None)
                        nuovi.append(x)
                    for x in nuovi:
                        r.addprevious(x)
                    r.getparent().remove(r)
                    (self.fatti if valore is not None else self.gialli).append(valore if valore is not None else self._t(p)[:80])
                    return
        raise SystemExit(f"{self.file}: spazio {n} non trovato in «{par if isinstance(par, str) else self._t(p)[:60]}»")

    def casella(self, par, dopo, stato="x", dentro=None):
        """Casella seguita dal testo `dopo` nel paragrafo che contiene `par`. stato: x = spuntata, ? = la conferma l'impresa (gialla, vuota)."""
        p = self._par(par, dentro) if isinstance(par, str) else par
        B = [s for s in p.iter(qn("w:sdt")) if s.find(".//" + W14 + "checkbox") is not None]
        for i, s in enumerate(B):
            seg, x = "", s.getnext()
            while x is not None and x not in B:
                seg += self._t(x); x = x.getnext()
            if seg.strip().startswith(dopo):
                r = next(s.iter(qn("w:r")))
                if stato == "x":
                    s.find(".//" + W14 + "checked").set(W14 + "val", "1")
                    r.find(qn("w:t")).text = "☒"
                    self._stile(r, BLU)
                    self.fatti.append("☒ " + seg.strip()[:70])
                else:
                    self._stile(r, None, True)
                    self.gialli.append("☐ " + seg.strip()[:70])
                return
        raise SystemExit(f"{self.file}: casella «{dopo}» non trovata in «{self._t(p)[:70]}»")

    def sostituisci(self, vecchio, nuovo):
        n = 0
        for t in self.d.element.body.iter(qn("w:t")):
            if vecchio in (t.text or ""):
                r = t.getparent()
                a, b = t.text.split(vecchio, 1)
                for s, tipo in ((a, 0), (nuovo, 1), (b, 0)):
                    x = copy.deepcopy(r); y = x.find(qn("w:t")); y.text = s; y.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                    if tipo:
                        self._stile(x, BLU)
                    if s:
                        r.addprevious(x)
                r.getparent().remove(r); n += 1
        if not n:
            raise SystemExit(f"{self.file}: «{vecchio}» non trovato")
        self.fatti.append(nuovo)

    def fascia(self, testo):
        for s in self.d.sections:
            h = s.header
            p = h.paragraphs[0].insert_paragraph_before()
            r = p.add_run(testo); r.bold = True; r.font.size = docx.shared.Pt(9); r.font.color.rgb = docx.shared.RGBColor(200, 0, 0)
            p.alignment = 1

    def salva(self, dove):
        self.d.save(dove)


def dichiarante(m, i, t_pers=1, t_imp=2, singolo="concorrente singolo (art. 65"):
    """Le due tabelle iniziali, uguali in tutti gli allegati, e le caselle di chi firma e come partecipa."""
    m.campo("Il/La sottoscritto/a", i["firma"]["nome"], t_pers)
    m.campo("Nato/a a", i["firma"]["nato"], t_pers)
    m.campo("Codice fiscale", i["firma"]["cf"], t_pers)
    m.campo("Residente in", i["firma"]["residenza"], t_pers)
    m.casella("titolare / legale rappresentante", "titolare / legale rappresentante")
    for e, k in (("Denominazione", "nome"), ("Forma giuridica", "forma"), ("Sede legale", "sede"), ("Sede operativa", "sede_op"), ("Codice fiscale / Partita IVA", "cf_piva"),
                 ("Domicilio digitale", "pec"), ("Telefono", "contatti"), ("Iscrizione C.C.I.A.A.", "cciaa")):
        m.campo(e, i[k], t_imp)
    if singolo:
        m.casella(singolo, "concorrente singolo (art. 65")


def firma(m, i, nome=None):
    """Data e firma restano all'impresa; il nome di chi firma si scrive dove la casella è vuota."""
    for t in m.d.tables:
        if t.rows[0].cells[0].text.strip() == "Luogo e data":
            for r in t.rows[1:]:
                if "Mandante" in r.cells[1].text:
                    continue
                m.cella(r.cells[0], "da mettere alla firma", True)
                if not r.cells[1].text.strip():
                    m.cella(r.cells[1], nome or f"{i['firma']['nome']}, {i['firma']['qualifica']}")


def privacy(m):
    m.casella("dichiara di aver preso visione dell’informativa", "dichiara di aver preso", "?")
    m.casella("autorizza ed esprime il consenso, per quanto occorra", "autorizza ed esprime", "?")
