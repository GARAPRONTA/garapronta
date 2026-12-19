# Studio: ribasso previsto più vicino alla realtà (19/12/2026)

Test: 2.000 gare del secondo semestre 2025 (prezzo più basso e offerta più vantaggiosa), previste usando solo
quello che si sapeva PRIMA della gara. Modello addestrato su 6.000 gare gen. 2024 - giu. 2025.

| Metodo | errore medio | errore mediano | entro ±3 punti | entro ±5 punti | ribasso vero nell'intervallo |
|---|---:|---:|---:|---:|---:|
| vicine (produzione) | 6.28 | 4.45 | 38.5% | 54.2% | 45.0% |
| modello | 5.92 | 4.53 | 37.6% | 54.2% | 38.8% |
| oracolo (numero di offerte noto) | 5.35 | 3.98 | 40.9% | 59.4% | – |

## Per tipo di gara (errore medio)

| Tipo | gare | vicine | modello | oracolo |
|---|---:|---:|---:|---:|
| prezzo/aperta | 199 | 2.08 | 2.17 | 2.00 |
| prezzo/negoziata | 1503 | 6.64 | 6.21 | 5.59 |
| oepv/aperta | 84 | 7.30 | 5.97 | 6.42 |
| oepv/negoziata | 119 | 7.02 | 7.07 | 5.95 |
| prezzo/altro | 80 | 6.96 | 7.41 | 6.56 |

## Per numero di offerte arrivate (errore medio del modello)

| offerte | gare | errore medio |
|---|---:|---:|
| 1 | 288 | 7.06 |
| 2 | 305 | 7.31 |
| 3-4 | 590 | 6.47 |
| 5-9 | 468 | 5.60 |
| 10-19 | 147 | 4.54 |
| 20+ | 202 | 2.36 |
