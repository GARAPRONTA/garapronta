# GaraPronta — cosa riceve un'impresa

## Iscrizione (index.html)
- Si scelgono fino a 3 regioni oppure tutta Italia, tutte le categorie OG e OS (con "Mostra tutte") e una classifica SOA per ogni categoria.
- Si escludono le gare oltre la propria classifica, con un margine del 20%.

  | Classifica | Limite |
  |---|---|
  | I | 258.000 € |
  | II | 516.000 € |
  | III | 1.033.000 € |
  | III-bis | 1.500.000 € |
  | IV | 2.582.000 € |
  | IV-bis | 3.500.000 € |
  | V | 5.165.000 € |
  | VI | 10.329.000 € |
  | VII | 15.494.000 € |
  | VIII | illimitata |

- Se le regioni dell'impresa hanno meno di 5 occasioni nel giorno, si aggiungono le regioni confinanti, segnate "Regione vicina".

## L'email del mattino, sezione per sezione
1. **I tuoi enti:** cosa hanno fatto ieri gli enti che l'impresa segue (affidamenti, inviti, bandi, elenchi, esiti). Gli enti seguiti sono quelli scelti con un clic più i primi 15 della mappa, meno quelli tolti.
2. **Inviti e bandi**, ognuno con:
   - badge: "Puoi partecipare", "Ti serve un partner", "Supera la tua classifica", "Regione vicina", "🤝 Partner possibili", "📊 Computo";
   - **Cosa si fa:** 3-4 righe sul lavoro vero, cioè problema e luogo esatto, fasi e tecniche, quantità dal computo, condizioni di cantiere e durata;
   - **Lavorazioni principali** raggruppate per tipo, con la percentuale sull'importo. Le scrive il resoconto; se manca, si prendono dalle voci più pesanti del computo;
   - **Ribasso che vince in gare simili:** mediana dello stesso tipo di lavori e fascia d'importo. Si cerca nello stesso ente, poi provincia, regione e Italia, con almeno 6 gare;
   - **Fino a che ribasso conviene:** il ribasso che vince di solito e il ribasso limite con spese generali al 10% e al 15% (nessuna cifra di "margine");
   - link **"Leggi la descrizione completa"** alla scheda web.
3. **Elenchi operatori** aperti.
4. **Cercano proprio te:** gare dove la categoria dell'impresa è secondaria e quella prevalente non è sua.
5. **Chi ha vinto ieri:** esiti con ribasso e nome dell'impresa (anche ditte individuali).
6. **Enti da conoscere**, il lunedì o con MAPPA=1: chi affida i lavori dell'impresa senza bando, con link alla mappa web.
7. **Lavori senza gara:** affidamenti diretti della zona.
8. **A chi sono andati i lavori.**
9. **Piè di pagina:** attribuzione dei dati ANAC (CC BY-SA 4.0) e link alla privacy.

## La scheda web di ogni gara (g/CIG.html)
- Pulsante "Avviso ufficiale ANAC" (pubblicitalegale.anticorruzione.it/bandi/ID), sempre funzionante. Avviso rosso se il link dell'ente non porta alla gara.
- Cosa si fa, lavorazioni principali con le barre, "In breve" con la fonte di ogni punto.
- **Quanto si ribassa per vincere:** gare simili e "Quanto ti resta".
- **Analisi del computo metrico (dal 29/11):** costi della manodopera (non ribassabili, art. 41 c. 14) e della sicurezza letti dal disciplinare o dal quadro d'incidenza; "Quanto ti resta" applica il ribasso solo alla parte ribassabile; "Dove guadagni e dove rischi" (margine per lavorazione al ribasso tipico, NP molto sotto le voci simili); "Quantità da controllare" (computo contro relazione, solo quantità complessive); voci complete in una tendina chiusa con freccetta. tutte le voci nell'ordine del progetto, ognuna col prezzo del prezzario in vigore (stesso codice, oppure ≈ voce più simile), differenza %, importo e peso; totale del computo a prezzi 2026; per ogni nuovo prezzo (NP) o voce senza codice le 3 voci più simili del prezzario in vigore (descrizione + misure + unità di misura) con prezzo e scarto; stesso codice ma prezzo molto diverso = "da verificare"; computo aggiornato scaricabile in CSV (g/computo/CIG.csv). Prima c'era anche:
  - voci e totale;
  - prezzario usato e anno; confronto con il prezzario in vigore (per esempio "−3,3% rispetto al 2026");
  - peso delle prime 3 voci;
  - prezzi da vecchie edizioni;
  - nuovi prezzi da controllare (NP), confrontati con voci simili del prezzario.
- **Trova partner:** imprese con SOA valida nella categoria mancante, vicino all'ente.

## Regole di calcolo
- I prezzi dei prezzari includono 15% di spese generali e 10% di utile, quindi RICARICO = 1,15 × 1,10 = 1,265.
- Margine = (1 − ribasso) × (1 + differenza tra prezzi del progetto e prezzario attuale) × 1,265 − 1.
- Ribasso limite (utile zero) con spese generali sg: ricavo minimo x = (1+sg)/(1,265·(1+diff)); con manodopera non ribassabile q: r = 1 − (x−q)/(1−q). Teramo (q 22,7%, diff −2,3%): 14,2% con sg 10%, 9,0% con sg 15%. ERRORE CORRETTO il 29/11: prima il "margine" era calcolato sui soli costi di cantiere, senza togliere le spese generali (16% mostrato, utile vero circa 1%).
- Chiave delle gare simili: `{E|P|R|I}|chiave|categoria|fascia|criterio`.
  - Fasce: f1 sotto 150.000 €, f2 sotto 1 milione, f3 sotto 5,382 milioni, f4 sopra.
  - Criterio: prezzo o OEPV.
- Categoria prevalente: prima la OG, poi le altre. Le categorie PVL arrivano senza ordine.

## Altre pagine pubbliche
- prezzi.html: ricerca gratuita nei prezzari regionali. Mostra il prezzo e il costo vivo stimato (prezzo / 1,265).
- Mappe degli enti per impresa, generate da scrivi_mappe().

## Esempio reale: Teramo (CIG BDEB9D9F6E, OS21, 161.470 €)
- **Cosa si fa:** messa in sicurezza della parete rocciosa lungo la SP 37 tra Castelli e Arsita.
  - Disgaggio su circa 540 m².
  - Circa 640 m di chiodature con barre GEWI Ø32 lunghe 5 m.
  - Rete a doppia torsione con funi su circa 590 m².
  - Muretto di sottoscarpa in c.a. e pietra, circa 25 m.
  - Durata 120 giorni.
- **Lavorazioni:** chiodature e tiranti 45%, rete e funi 29%, muretto 14%, pulizia e disgaggio 10%, trasporti 2%.
- **Computo:** 33 voci per 158.964 €, prezzario Abruzzo 2025, prezzi del 3,3% sotto il 2026, prime 3 voci pari al 62%.
- **Ribasso:** 6 gare OS21 tra 150.000 € e 1 milione della stessa Provincia di Teramo.

## Scheda web dal 29/11 sera (ordine delle sezioni)
1. Titolo, importo, cosa si fa, lavorazioni principali, pulsanti documenti.
2. **Puoi partecipare?** Categorie richieste con importo e classifica minima (già con l'aumento di un quinto, all. II.12). Importi per categoria letti dalla tabella del disciplinare SOLO per le categorie dell'avviso ANAC e solo se la somma sta tra 85% e 110% dell'importo; altrimenti solo le categorie ANAC (importo solo se la categoria è una). Prevalente = categoria di importo più alto. Semaforo calcolato nel browser con le SOA dell'impresa (link email con ?soa=OG3-II,...; oppure casella da compilare, ricordata nel browser): verde da solo, giallo con partner o "controlla le scorporabili", rosso senza prevalente. Sotto 150.000 €: SOA non obbligatoria (art. 28 all. II.12). Sopralluogo, subappalto/avvalimento limitati, garanzia provvisoria.
3. **Date e tempi:** sopralluogo obbligatorio, ultimo giorno chiarimenti, scadenza offerta, pulsante "Aggiungi al calendario" (.ics con promemoria 2 giorni prima); durata, lavori al giorno, penale per ritardo (‰ e € al giorno), anticipazione.
4. **Quanto si ribassa per vincere** + **Contro chi giochi** (ultimi 36 mesi, stesso ente o provincia e categoria: gare, offerte tipiche, chi vince più spesso; indice "conc" della banca dati) + nota su esclusione automatica + **Fino a che ribasso conviene** (tabella spese generali 10/13/15/17%).
5. Analisi del computo: niente più margine per voce; "Voci da guardare" = voci ≥2% pagate ≥5% sotto o sopra il prezzario in vigore, NP molto sotto la voce simile.
6. Partner, In breve, dati.
Tutto letto con regole sul testo (pipeline/requisiti.py), senza IA: se un dato non si trova non si mostra.

## Lavori in arrivo (dal 29/11)
- Ogni lunedì nell'email: "Le gare che usciranno", fino a 6 lavori già finanziati nella sua regione e nelle sue categorie probabili, solo con progettazione già affidata o probabilità di gara entro 12 mesi ≥30% (prima quelli con progettazione), importo, ente, comune e "progettazione già affidata" se c'è; link alla pagina della regione filtrata per categoria.
- Pagine pubbliche: g/arrivo/ (Italia), g/arrivo/<regione>.html (i 600 più grandi, filtri categoria e provincia), g/arrivo/p/<SIGLA>.html (fino a 800 per provincia), con link alla scheda OpenCUP di ogni lavoro e la tabella "Come leggerlo" con lo storico.
- Sulle gare nuove: "🔭 Era tra i lavori in arrivo da <mese>" quando il CUP era già stato segnalato (funziona quando l'avviso porta il CUP; gli avvisi PVL oggi non lo portano, quindi vale soprattutto con i dati ANAC mensili).
