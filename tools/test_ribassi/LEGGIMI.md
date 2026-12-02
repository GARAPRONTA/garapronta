# Test sullo storico del motore "quanto si ribassa per vincere" (2/12/2026)

Dati: indici/esiti_lavori.csv.gz (48.144 gare di lavori aggiudicate, ANAC, pubblicate 2023-2025; workflow esiti.yml).
Regola del test: per ogni gara si "prevede" il ribasso usando SOLO le gare aggiudicate prima della sua pubblicazione.
Pesi tarati sul primo semestre 2025 (tune.py), verificati sul secondo semestre 2025 (finale.py, variante.py).

| Secondo semestre 2025 (2.000 gare)       | Metodo vecchio (fasce) | Gare gemelle |
|------------------------------------------|------------------------|--------------|
| Tutte: errore medio                      | 6,79 punti             | 6,34 punti   |
| Tutte: ribasso vero nell'intervallo dato | 38,5%                  | 47,3%        |
| Aperte al prezzo più basso: errore medio | 4,87 punti             | 1,89 punti   |
| Aperte al prezzo più basso: entro ±3     | —                      | 79%          |
| Negoziate al prezzo più basso            | 6,89 punti             | 6,77 punti   |

Le negoziate dipendono soprattutto da quante imprese offrono (1 offerta: 4%, 3: 12%, 10-20: 19% di ribasso mediano):
per quelle la scheda mostra gli scenari per numero di offerte. Nelle gare a offerta più vantaggiosa il prezzo pesa poco.
Ordine: python3 prep.py, backtest.py, tune.py, finale.py, variante.py (macro-area: penalità 3 scelta).
