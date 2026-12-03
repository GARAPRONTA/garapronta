"""Misura quanto testo arriverebbe al lettore con i filtri a strati (zero token: è tutto codice).

Strato 0: testo originale salvato (tutti i documenti, interi).
Strato 1: riduci.py (frasi standard, doppioni, righe di soli numeri).
Strato 2: via le righe senza almeno 3 parole vere (tavole, tabulati di calcolo, quote).
Strato 3: documenti tecnici di calcolo/grafici: solo le righe con parole che contano per chi fa l'offerta.
Uso: python3 tools/misura_filtri.py CIG [CIG ...]
"""
import re, sys
sys.path.insert(0, "tools")
from riduci import riduci

PAROLA = re.compile(r"[A-Za-zÀ-ÿ]{4,}")
AMMINISTRATIVI = re.compile(r"disciplinar|bando|avviso|invito|capitolat|csa|contratt|quadro.?econ|q\.?e\.?\b|determin|"
                            r"relazione.?(generale|tecnica|illustrativ)|cronoprogramm|computo|elenco.?prezz|psc|sicurezza|"
                            r"criteri|domanda|modell|dgue|offerta|quesit|chiariment|rettific", re.I)
RILEVANTE = re.compile(r"vincol|interferenz|ferrovi|\brfi\b|anas|bonific|amianto|ordign|bellic|sottoserviz|falda|"
                       r"orari|traffico|senso unico|chiusur|deviazion|demoliz|permess|autorizz|nulla.?osta|parere|"
                       r"prescri|obblig|onere|a carico|non compres|penal|sopralluog|fasi|lotto|accesso|cantiere|"
                       r"rischi|attenzione|esclus|divieto|vietat|limit|notturn|festiv|stagion|tutela|paesaggist|"
                       r"archeolog|soprintend|idraulic|esondaz|frana|ponteggi|gru|scavo|rumore|polver|discarica|rifiut", re.I)


def strati(cig):
    testo, s = riduci(cig)
    s2 = s3 = 0
    for blocco in testo.split("\n\n##### DOCUMENTO: ")[1:]:
        testa, _, corpo = blocco.partition("\n")
        righe = [r for r in corpo.split("\n") if len(PAROLA.findall(r)) >= 3]
        s2 += sum(len(r) for r in righe)
        if AMMINISTRATIVI.search(testa):
            s3 += sum(len(r) for r in righe)
        else:
            s3 += sum(len(r) for r in righe if RILEVANTE.search(r))
    return s["prima"], s["dopo"], s2, s3


if __name__ == "__main__":
    tot = [0, 0, 0, 0]
    for cig in sys.argv[1:]:
        v = strati(cig)
        tot = [a + b for a, b in zip(tot, v)]
        print(f"{cig}: originale {v[0]:>11,} · strato1 {v[1]:>10,} · strato2 {v[2]:>10,} · strato3 {v[3]:>10,}  (~{v[3]//4:,} token)")
    print(f"TOTALE: originale {tot[0]:,} · strato1 {tot[1]:,} · strato2 {tot[2]:,} · strato3 {tot[3]:,}  (~{tot[3]//4:,} token)")
