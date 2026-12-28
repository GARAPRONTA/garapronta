"""Controllo di completezza delle schede delle gare degli abbonati (solo gare con documenti scaricati).
Per ogni gara: quali sezioni ci sono e quali mancano. Scrive abbonati/verifica_schede.json e stampa una tabella.
Uso: python3 tools/verifica_schede.py"""
import json, os, re

SEZIONI = {   # nome breve -> titolo della sezione nella scheda
    "cosa_si_fa": "Cosa si fa",
    "lavorazioni": "Lavorazioni principali",
    "partecipa": "Puoi partecipare?",
    "date": "Date e tempi",
    "cantiere": "Il cantiere",
    "ribassi": "Ribasso nelle ",
    "concorrenti": "Chi vince",
    "ribasso_limite": "Da sapere prima di offrire",
    "conti": "Computo e progetto: i conti tornano?",
    "computo": "Analisi del computo metrico",
    "voci_peso": "Le voci che pesano di più",
    "lavoro_sicurezza": "Costo del lavoro e sicurezza",
    "in_breve": "In breve",
}
# sezioni che dipendono dal computo: se il computo non è pubblicato la scheda deve dirlo, non è un buco nostro
DAL_COMPUTO = {"lavorazioni", "conti", "computo", "voci_peso", "lavoro_sicurezza"}

gare = json.load(open("abbonati/gare.json"))["gare"]
out, tot, piene = {}, 0, 0
for cig, g in sorted(gare.items(), key=lambda x: x[1]["giorno"]):
    if g["documenti"] != "ok" or g.get("settore"):      # impianti e servizi tecnici hanno una scheda diversa (pag_settori): non si misurano con queste sezioni
        continue
    tot += 1
    f = f"g/{cig}.html"
    html = open(f, encoding="utf-8").read() if os.path.exists(f) else ""
    titoli = " | ".join(re.findall(r"<(?:h[23]|summary)[^>]*>([^<]*)", html))
    manca = [k for k, t in SEZIONI.items() if t not in titoli]
    if not html:
        manca = ["SCHEDA VUOTA"]
    if g.get("parziale"):        # scaricati solo moduli o allegati: mancano disciplinare/bando/capitolato, la scheda non è completa
        manca = ["DOCUMENTI INCOMPLETI"] + manca
    if not g["computo"] or "solo il computo della sicurezza" in html or "non si lascia leggere" in html or "Lettura da verificare" in html:
        # computo assente o illeggibile: va bene solo se la scheda lo spiega (card "Analisi del computo metrico" con il motivo)
        spiegato = "Analisi del computo metrico" in titoli
        manca = [k for k in manca if k not in DAL_COMPUTO] + ([] if spiegato else ["COMPUTO (senza spiegazione)"])
    if "concorrenti" in manca and "Chi vince" in html:      # la sezione c'è, dentro "Da sapere prima di offrire"
        manca.remove("concorrenti")
    out[cig] = {"ente": g["ente"], "manca": manca, "computo": g["computo"]}
    piene += not manca
    print(f"{cig}  {g['ente'][:34]:34}  {'COMPLETA' if not manca else 'manca: ' + ', '.join(manca)}")
json.dump({"gare": tot, "complete": piene, "dettaglio": out}, open("abbonati/verifica_schede.json", "w"), ensure_ascii=False, indent=1)
print(f"\nSchede complete: {piene}/{tot} gare con documenti")
