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

## 4. Nella scheda: "Ribasso consigliato" (21/12/2026)
- Il ribasso consigliato lo calcola la pagina solo quando l'impresa scrive **fino a che ribasso può arrivare** (dato suo:
  noi non ipotizziamo costi né spese generali). Con esclusione automatica: il ribasso più basso, entro quel limite, che
  arriva al 95% della probabilità massima; se il limite la tiene lontana dalla fascia buona lo dice. Senza esclusione più
  ribassi più vinci: consigliato = il suo limite, con la curva per vedere quanto perde scendendo.
- Cursore "Prova un ribasso": vinci X volte su 100 e valore del contratto (parte soggetta a ribasso scontata + manodopera
  e sicurezza se trovate nei documenti). Il calcolo nella pagina è lo stesso di `ribassi.prob_vittoria` (provato: stessi numeri).
- Prima del limite, una frase di fatti (`riassunto_curva`): senza esclusione "1 volta su 2 con A%, 3 su 4 con B%"; con
  esclusione "si vince più spesso intorno a / tra ... circa N volte su 100" e, sotto 12 su 100, "quasi un sorteggio".
  La stessa frase va nell'email. Se i documenti non dicono se c'è l'esclusione: pulsanti Sì / No nella pagina.
- Diciture: mai "il ribasso che vince"; il ribasso previsto dal modello si chiama "Ribasso tipico dei vincitori".

Ordine per rifare: `pit.py 1500` → `backtest.py` → `costruisci.py`.
