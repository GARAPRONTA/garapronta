import re, json, gzip, glob

REG = ("bando", "disciplinare", "lettera_invito", "avviso")
# (peso, regola): le frasi che dichiarano il criterio pesano 3, gli indizi 1
P_REG = [(3, r"criterio (?:del|di) (?:minor|miglior) prezzo|criterio del prezzo pi[uù] basso"),
         (3, r"criteri[oa] (?:di aggiudicazione|del)\s*[:.]?\s*(?:prescelto\s*)?\(?(?:il |del |quello del )?(?:minor prezzo|miglior prezzo|prezzo pi[uù] basso|massimo ribasso)"),
         (3, r"(?:aggiudica\w*|affidat\w*)[^.]{0,60}(?:al|con il|secondo il|mediante il) (?:criterio del )?(?:minor prezzo|prezzo pi[uù] basso)"),
         (1, r"art(?:icolo|\.)?\s*108,?\s*(?:comma|c\.)\s*3\b"),
         (2, r"(?<!non )(?<!non si applica l')(?<!non si procede all')esclusione automatica delle offerte (?:anomale|che presentano)"),
         (1, r"massimo ribasso (?:percentuale|unico|sull)"),
         (2, r"(?:nessuna|senza|non (?:è )?(?:richiesta|prevista) (?:alcuna |l')?)offerta tecnica")]
O_REG = [(3, r"miglior rapporto qualit[aà] ?/ ?prezzo"),
         (3, r"criterio dell'offerta economicamente pi[uù] vantaggiosa"),
         (3, r"criteri[oa] di aggiudicazione\s*[:.]?\s*(?:prescelto\s*)?\(?(?:l'|dell'|quello dell')?offerta economicamente pi[uù] vantaggiosa(?! .{0,40}minor prezzo)"),
         (1, r"offerta economicamente pi[uù] vantaggiosa(?! .{0,40}minor prezzo)"),
         (1, r"art(?:icolo|\.)?\s*108,?\s*(?:comma|c\.)\s*[12]\b"),
         (2, r"busta (?:tecnica|b[ -]+offerta tecnica)"), (2, r"commissione giudicatrice"),
         (2, r"punteggio (?:tecnico|relativo all'offerta tecnica|dell'offerta tecnica)"),
         (2, r"criteri (?:e sub-?criteri )?di valutazione dell'offerta tecnica"),
         (2, r"\b(?:70|80|75|85|90) ?punti\b[^.]{0,80}offerta tecnica|offerta tecnica[^.]{0,80}\b(?:70|80|75|85|90) ?punti\b")]

def punteggi(t):
    t = t.replace("’", "'").replace("`", "'").replace("della offerta", "dell'offerta").replace("dell' offerta", "dell'offerta")
    p = sum(w * len(re.findall(x, t)) for w, x in P_REG)
    o = sum(w * len(re.findall(x, t)) for w, x in O_REG)
    return p, o

def decidi(t, forte=False):
    p, o = punteggi(t)
    k = 3 if forte else 2
    m = 4 if forte else 2
    if p >= m and p >= k * o: return "prezzo", p, o
    if o >= m and o >= k * p: return "oepv", p, o
    return None, p, o

def criterio_documenti(cig, testi_glob="testi/*/*/*/{cig}/testi.json.gz"):
    for f in sorted(glob.glob(testi_glob.format(cig=cig)), reverse=True)[:1]:
        d = json.load(gzip.open(f, "rt"))
        reg = [x for x in d if x.get("tipo") in REG]
        altri = [x for x in d if x.get("tipo") not in REG + ("computo", "elenco_prezzi", "relazione", "dgue")]
        for gruppo, forte in ((reg, False), (altri, True)):
            if not gruppo: continue
            t = re.sub(r"\s+", " ", " ".join(x.get("testo") or "" for x in gruppo).lower())
            c, p, o = decidi(t, forte)
            if c: return c
    return None
