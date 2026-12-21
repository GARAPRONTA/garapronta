# Backtest dei ribassi senza guardare il futuro (21/12/2026)

Per ogni gara di lavori pubblicata nel 2o semestre 2025 (3.806 gare ANAC aggiudicate, prezzo più basso e offerta più vantaggiosa)
il valore è calcolato usando SOLO le gare con aggiudicazione precedente al giorno di pubblicazione. Scelte (quante gare, media o
mediana, filtri) fatte sul 1o semestre 2025; qui il verdetto sul 2o semestre, mai usato per scegliere. Errore = |valore - ribasso vero|.

Uso: `python3 tools/test_ribassi/backtest_v2.py` poi `python3 tools/test_ribassi/ml_v2.py`.

## Aperte al prezzo più basso (371 gare)

| Metodo | errore medio | errore mediano | entro ±1 | entro ±2 | entro ±3 | sbilanciamento |
|---|---:|---:|---:|---:|---:|---:|
| Mediana delle 10 gare più simili (IN SCHEDA dal 21/12) | 2,07 | 0,91 | 52% | 68% | 78% | +0,17 |
| Media delle 10 gare più simili | 2,37 | 1,34 | 42% | 65% | 75% | -0,22 |
| Mediana pesata delle 30 più simili (prima) | 2,05 | 0,89 | 52% | 66% | 78% | +0,10 |
| Media 20 gare con filtri netti (SOA, importo ±50%, tipo, più vicine) | 2,93 | 1,99 | 33% | 50% | 68% | -0,39 |
| Mediana 20 gare con filtri netti | 2,60 | 1,12 | 46% | 63% | 71% | -0,10 |
| Modello statistico (non verificabile riga per riga) | 1,94 | 0,79 | 55% | 70% | 81% | +0,27 |
| Ultima gara dello stesso ente | 1,98 | 0,81 | 55% | 67% | 76% | +0,69 |
| Mediana di tutta Italia | 5,87 | 5,14 | 16% | 33% | 41% | -2,35 |

## Negoziate al prezzo più basso (2875 gare)

| Metodo | errore medio | errore mediano | entro ±1 | entro ±2 | entro ±3 | sbilanciamento |
|---|---:|---:|---:|---:|---:|---:|
| Mediana delle 10 gare più simili (IN SCHEDA dal 21/12) | 6,85 | 5,04 | 12% | 24% | 34% | -0,01 |
| Media delle 10 gare più simili | 6,90 | 5,74 | 10% | 19% | 27% | +0,29 |
| Mediana pesata delle 30 più simili (prima) | 6,75 | 5,11 | 13% | 24% | 34% | -0,35 |
| Media 20 gare con filtri netti (SOA, importo ±50%, tipo, più vicine) | 7,41 | 6,53 | 8% | 16% | 24% | +0,02 |
| Mediana 20 gare con filtri netti | 7,32 | 5,89 | 10% | 19% | 28% | -0,36 |
| Modello statistico (non verificabile riga per riga) | 6,17 | 4,77 | 12% | 23% | 33% | +0,13 |
| Ultima gara dello stesso ente | 7,44 | 5,17 | 13% | 24% | 34% | -0,08 |
| Mediana di tutta Italia | 8,26 | 7,18 | 7% | 13% | 19% | -1,66 |

## Aperte, offerta più vantaggiosa (155 gare)

| Metodo | errore medio | errore mediano | entro ±1 | entro ±2 | entro ±3 | sbilanciamento |
|---|---:|---:|---:|---:|---:|---:|
| Mediana delle 10 gare più simili (IN SCHEDA dal 21/12) | 6,94 | 4,71 | 10% | 21% | 31% | -1,64 |
| Media delle 10 gare più simili | 6,87 | 5,28 | 10% | 21% | 28% | -0,73 |
| Mediana pesata delle 30 più simili (prima) | 6,94 | 5,10 | 12% | 20% | 32% | -1,56 |
| Media 20 gare con filtri netti (SOA, importo ±50%, tipo, più vicine) | 7,31 | 5,10 | 9% | 15% | 26% | -1,00 |
| Mediana 20 gare con filtri netti | 7,59 | 5,42 | 8% | 15% | 26% | -2,38 |
| Modello statistico (non verificabile riga per riga) | 6,22 | 4,75 | 10% | 24% | 31% | +0,44 |
| Ultima gara dello stesso ente | 6,43 | 4,14 | 17% | 33% | 43% | +0,25 |
| Mediana di tutta Italia | 7,97 | 7,10 | 11% | 15% | 24% | -2,37 |

## Negoziate, offerta più vantaggiosa (225 gare)

| Metodo | errore medio | errore mediano | entro ±1 | entro ±2 | entro ±3 | sbilanciamento |
|---|---:|---:|---:|---:|---:|---:|
| Mediana delle 10 gare più simili (IN SCHEDA dal 21/12) | 7,35 | 4,70 | 10% | 19% | 29% | -0,62 |
| Media delle 10 gare più simili | 6,85 | 5,29 | 9% | 18% | 27% | +0,67 |
| Mediana pesata delle 30 più simili (prima) | 7,12 | 4,75 | 11% | 22% | 33% | -0,67 |
| Media 20 gare con filtri netti (SOA, importo ±50%, tipo, più vicine) | 7,20 | 5,75 | 11% | 19% | 24% | +0,34 |
| Mediana 20 gare con filtri netti | 7,64 | 5,19 | 12% | 24% | 33% | -1,45 |
| Modello statistico (non verificabile riga per riga) | 6,66 | 5,20 | 9% | 19% | 25% | +0,51 |
| Ultima gara dello stesso ente | 7,58 | 4,95 | 22% | 29% | 41% | -1,91 |
| Mediana di tutta Italia | 6,94 | 4,91 | 10% | 20% | 26% | -3,34 |

## Lettura
- Media e filtri netti vanno peggio della mediana delle gare pesate: un paio di gare strane spostano la media.
- La mediana delle 10 gare più simili è precisa quanto il metodo di prima e si può verificare sulle 10 righe mostrate.
- Nelle negoziate nessun metodo scende sotto ~6 punti: il ribasso dipende da quante imprese offrono, che prima non si sa.
- Il modello statistico è più preciso nelle negoziate (6,2 contro 6,9) ma non è un dato verificabile: non mostrato.

## Ricerca del metodo migliore (ricerca_v3.py, 21/12/2026 sera)
Pesi di somiglianza, numero di gare (5-30) e media/mediana/media senza gli estremi ritarati sul 1o semestre 2025 per
ogni tipo di gara, verdetto sul 2o semestre con intervallo di confidenza al 95% (bootstrap, 2.000 ricampionamenti).
- Prezzo più basso, aperte: 2,07 -> 2,07 punti (differenza -0,14 .. +0,14: nessun miglioramento). Resta mediana delle 10.
- Prezzo più basso, negoziate: 6,85 -> 6,84 (-0,10 .. +0,09: nessun miglioramento). Resta mediana delle 10.
- Offerta più vantaggiosa, negoziate: 7,38 -> 6,58 (-1,33 .. -0,30: miglioramento certo). Aperte 6,94 -> 6,82 (incerto).
  Adottato: MEDIA delle 7 gare più simili, peso forte allo stesso ente, nessuna penalità per l'età.
- Incertezza dell'errore in scheda (95%): aperte prezzo 1,77-2,38 · negoziate prezzo 6,63-7,08.
