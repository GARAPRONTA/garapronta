# Curva "a questo ribasso vinci X volte su 100" (21/12/2026)

Niente costi, niente spese generali: solo quante volte, su 100 gare come quella, un ribasso avrebbe vinto.

## 1. Dati raccolti e verificati
- 264 gare vere con **soglia di anomalia pubblicata** dalla piattaforma (sommatoria, media, scarto medio, soglia; pagine
  pubbliche "dettaglio" e "table.php" di piattaforme TuttoGare/ASMECOMM, 2.312 pagine lette con 1 s di pausa, il programma
  si presenta come GaraPronta) unite per CIG al ribasso vincente e al numero di offerte ANAC.
  Accettate solo se: vincitore ANAC sotto la soglia pubblicata e numero di offerte dopo il taglio delle ali coerente con ANAC
  (672 soglie lette, 309 con esito ANAC, 264 coerenti). Elenco: `soglie_verificate.txt` (CIG|soglia|metodo|media|scarto).
- 1.500 gare ANAC del 2° semestre 2025 al prezzo più basso per la verifica senza soglia (`pit.py`).
- 15 verbali completi (elenco di tutte le offerte) raccolti prima, usati per capire i due regimi.

## 2. Forma delle offerte (distanza soglia - vincitore, quantili 10/25/50/75/90)
| zona | offerte | gare | distanza soglia-vincitore (punti) |
|---|---|---|---|
| Sud | 5-14 | 30 | 0,49 · 1,40 · 2,22 · 4,19 · 5,32 |
| Sud | 15-49 | 51 | 0,001 · 0,007 · 0,031 · 0,10 · 0,37 |
| Sud | 50+ | 39 | 0,002 · 0,003 · 0,008 · 0,026 · 0,059 |
| Centro-Nord | 5-14 | 92 | 0,19 · 0,52 · 1,21 · 2,24 · 4,36 |
| Centro-Nord | 15-49 | 7 | 0,14 · 0,19 · 0,71 · 2,01 · 2,28 |
| Centro-Nord | 50+ | 17 | 0,007 · 0,012 · 0,021 · 0,032 · 0,12 |
Con 15 offerte o più (al Sud) e 50 o più (ovunque) le offerte si ammucchiano: la soglia sta a centesimi dal vincitore e
la gara è quasi un sorteggio.

## 3. Verifica sullo storico (gare mai viste)
- Senza soglia: il ribasso vero cade sotto il livello X% delle gemelle 13/27/50/73/87 volte su 100 per X = 10/25/50/75/90
  (gemelle un po' strette): tarato con la mappa `pit_tutte`; fuori campione 9/22/48/74/89.
- Probabilità che arrivino meno di 5 offerte (dalle gemelle): previsto 0,06/0,31/0,51/0,70/0,89, vero 0,07/0,40/0,57/0,69/0,82.
- Con esclusione automatica e almeno 5 offerte (257 gare, ogni gara pesa uguale): prima della taratura il calcolo era
  troppo ottimista (previsto 25-40, vero ~10); dopo la taratura isotonica, in validazione incrociata a metà:
  previsto 1/4/6,5/9 → vero 2/4/7/8 (prima metà) e 0,6/3,3/6,8/10,5 → 0,4/2,4/7,7/7 (seconda). Massimo realistico ~9 su 100.

## 4. Nella scheda
`pipeline/ribassi.prob_vittoria` / `curva_vittoria`, dati in `indici/curva_vittoria.json` (`costruisci.py`).
Tabella "A questo ribasso vinci X volte su 100" nella sezione "Quanto si ribassa per vincere", per i ribassi 10°/25°/50°/
75°/90° percentile delle gemelle e il ribasso previsto. Se i documenti non dicono se c'è l'esclusione automatica si
mostrano due colonne (con / senza).

Ordine per rifare: `pit.py 1500` → `backtest.py` → `costruisci.py`.
