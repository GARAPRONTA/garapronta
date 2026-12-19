"""SOGLIA DI ANOMALIA dai documenti di gara (19/12/2026), solo codice: zero token.

Per ogni gara con i documenti salvati legge i documenti che regolano la gara (disciplinare, bando, lettera d'invito,
avviso, pagina della gara) e ricava:
  - esclusione_automatica: "si" / "no" / None (non trovata) — art. 54 del Codice: con il prezzo più basso e almeno
    5 offerte ammesse si escludono in automatico le offerte sopra la soglia di anomalia;
  - metodo: "A" / "B" / "C" (allegato II.2 del Codice) o None; "sorteggio" se la stazione appaltante lo sorteggia;
  - citazione: la frase da cui è stato preso il dato (per la verifica).
Perché conta: con l'esclusione automatica vince l'offerta più alta SOTTO la soglia, quindi il ribasso vincente dipende
dal metodo di calcolo. ANAC non pubblica il metodo: lo salviamo noi gara per gara e lo uniamo agli esiti quando escono
(indici/soglia_anomalia.json), così il modello dei ribassi potrà imparare l'effetto di ciascun metodo.

Uso: python3 tools/soglia_anomalia.py            (tutte le gare dell'archivio, aggiorna il file)
     python3 tools/soglia_anomalia.py CIG ...    (solo quelle, stampa)
"""
import glob, gzip, json, os, re, sys

OUT = "indici/soglia_anomalia.json"
REGOLE = re.compile(r"disciplinar|bando|lettera|invito|avviso|PAGINA DELLA GARA|norme di partecipazione|capitolato d.oneri", re.I)
FRASE = re.compile(r"[^.;]{0,400}esclusione\s+automatica[^.;]{0,400}", re.I)
NO = re.compile(r"\bnon\s+(?:si\s+)?(?:procede(?:rà)?|applica|applicherà|sarà\s+applicata|trova\s+applicazione|è\s+prevista|opera)"
                r"[^.;]{0,120}esclusione\s+automatica|esclusione\s+automatica[^.;]{0,60}\bnon\s+(?:si\s+applica|trova|è\s+prevista|opera)",
                re.I)
SI = re.compile(r"(?:si\s+)?procede(?:rà)?\s+(?:all[ae']?\s*)?esclusione\s+automatica|esclusione\s+automatica\s+(?:dalla\s+gara\s+)?delle\s+offerte"
                r"|sarà\s+applicata\s+l.esclusione\s+automatica|applica(?:zione)?\s+(?:del(?:l[a'])?\s+)?(?:l.)?esclusione\s+automatica", re.I)
METODO = re.compile(r"metodo\s+(?:di\s+calcolo\s+)?[\"“'‘]?([ABC])[\"”'’]?(?![A-Za-zà-ù])(?=[^.;]{0,120}(?:allegato\s+II\.?\s*2|anomali|soglia))"
                    r"|(?:allegato\s+II\.?\s*2|soglia\s+di\s+anomalia)[^.;]{0,160}metodo\s+(?:di\s+calcolo\s+)?[\"“'‘]?([ABC])[\"”'’]?(?![A-Za-zà-ù])",
                    re.I)
ANOM = re.compile(r"anomal|soglia|art(?:icolo|\.)\s*54|allegato\s+II\.?\s*2", re.I)   # l'esclusione automatica di cui si parla è quella delle offerte anomale
PREV = re.compile(r"categori[ae]\s+prevalente[^.;]{0,60}?\b(O[GS])\s?\.?\s?(\d{1,2})(?:\s?-?\s?([AB])\b)?"
                  r"|\b(O[GS])\s?\.?\s?(\d{1,2})(?:\s?-?\s?([AB])\b)?[^.;]{0,40}?\(?\s*prevalente\b", re.I)
SORTEGGIO = re.compile(r"sorteggi[a-z]*[^.;]{0,120}metod[oi]|metod[oi][^.;]{0,120}sorteggi", re.I)


def leggi(cig):
    docs = []
    for f in sorted(glob.glob(f"testi/*/*/*/{cig}/testi.json.gz")):
        try:
            docs += [d for d in json.load(gzip.open(f)) if REGOLE.search(d.get("nome") or "") or d.get("tipo") in
                     ("disciplinare", "bando", "lettera_invito", "avviso")]
        except Exception:
            pass
    return docs


def analizza(cig):
    docs = leggi(cig)
    if not docs:
        return None
    out = {"esclusione_automatica": None, "metodo": None, "citazione": None, "documento": None}
    for d in docs:
        t = re.sub(r"\s+", " ", d.get("testo") or "")
        if out["esclusione_automatica"] is None or out["esclusione_automatica"] == "no":
            m = None
            for m_ in NO.finditer(t):      # "con meno di 5 offerte non si procede all'esclusione automatica" è una condizione, non un no
                ctx = t[max(0, m_.start() - 200):m_.end() + 120]
                if not ANOM.search(ctx):
                    continue        # es. "causa di esclusione automatica e non trova applicazione il soccorso istruttorio"
                if not re.search(r"inferiore\s+a\s+(?:cinque|5)|meno\s+di\s+(?:cinque|5)|minore\s+di\s+(?:cinque|5)|"
                                 r"(?:cinque|5)\s+o\s+pi|pari\s+o\s+superiore\s+a\s+(?:cinque|5)|qualora|nel\s+caso", ctx, re.I):
                    m = m_
                    break
            if m and out["esclusione_automatica"] is None:
                out.update(esclusione_automatica="no", citazione=m.group(0)[:300], documento=d.get("nome"))
            m = next((x for x in SI.finditer(t) if ANOM.search(t[max(0, x.start() - 250):x.end() + 250])), None)
            if m and not NO.search(t[max(0, m.start() - 200):m.end() + 200]):
                out.update(esclusione_automatica="si", citazione=t[max(0, m.start() - 120):m.end() + 180][:400],
                           documento=d.get("nome"))
        if out["metodo"] is None:
            m = METODO.search(t)
            if m:
                out["metodo"] = (m.group(1) or m.group(2)).upper()
                sr = re.search(r"sconto\s+di\s+riferimento[^0-9]{0,40}(\d{1,2}(?:,\d{1,4})?)", t[m.start():m.end() + 400], re.I)
                if sr:          # metodo C: lo "sconto di riferimento" fissato dalla stazione appaltante
                    out["sconto_riferimento"] = float(sr.group(1).replace(",", "."))
                out["citazione_metodo"] = t[max(0, m.start() - 80):m.end() + 80][:300]
                out["documento_metodo"] = d.get("nome")
            elif SORTEGGIO.search(t):
                out["metodo"] = "sorteggio"
    voti = {}
    for d in docs:          # categoria prevalente scritta nei documenti (i dati ANAC non dicono quale sia)
        for m in PREV.finditer(re.sub(r"\s+", " ", d.get("testo") or "")):
            g = m.groups()
            c = (g[0] or g[3]).upper() + str(int(g[1] or g[4])) + ((g[2] or g[5] or "").upper() if (g[0] or g[3]).upper() == "OS" else "")
            voti[c] = voti.get(c, 0) + 1
    if voti:
        out["prevalente"] = max(voti, key=voti.get)
        out["prevalente_voti"] = voti
    if out["metodo"] in ("A", "B", "C") and out["esclusione_automatica"] is None:
        out["esclusione_automatica"] = "si"         # il metodo della soglia è indicato per l'esclusione automatica
    return out


def main(cigs):
    db = {}
    if os.path.exists(OUT):
        db = json.load(open(OUT))
    if not cigs:
        cigs = sorted({f.split("/")[-2] for f in glob.glob("testi/*/*/*/*/testi.json.gz")})
    n = 0
    for c in cigs:
        r = analizza(c)
        if r is None:
            continue
        g = glob.glob(f"testi/*/*/*/{c}")
        r["giorno"] = g[0][len("testi/"):-len(c) - 1] if g else None
        db[c] = r
        n += 1
        if len(sys.argv) > 1:
            print(c, json.dumps(r, ensure_ascii=False)[:600])
    json.dump(db, open(OUT, "w"), ensure_ascii=False, indent=0)
    tot = [v for v in db.values()]
    print(f"gare analizzate: {n} · archivio: {len(tot)} · esclusione automatica sì: "
          f"{sum(v['esclusione_automatica'] == 'si' for v in tot)} · no: {sum(v['esclusione_automatica'] == 'no' for v in tot)} · "
          f"metodo A/B/C: {sum(v['metodo'] in ('A', 'B', 'C') for v in tot)} · sorteggio: {sum(v['metodo'] == 'sorteggio' for v in tot)}")


if __name__ == "__main__":
    main(sys.argv[1:])
