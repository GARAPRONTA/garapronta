# GaraPronta — stato attuale

Aggiornato al 28 novembre 2026.

## In una frase
Il servizio gira da solo ogni giorno e manda un'email completa di gare, analisi e dati. Non incassa ancora: mancano dominio, partita IVA e account social, tutte cose che deve fare Pierfranco.

## Cos'è GaraPronta
- Avvisi automatici su gare d'appalto e affidamenti pubblici per le imprese edili italiane.
- Un solo marchio per tutti i settori degli appalti. Oggi è attivo solo "Lavori edili"; gli altri 7 settori (verde, pulizie, ecc.) verranno dopo.
- Nome scelto il 23/11/2026, dopo aver scartato "BandoGiusto" (dominio già preso). Concorrente diretto noto: AppaltoChiaro.
- Sito: https://garapronta.github.io/garapronta/ in stile "Liquid Glass" iPhone, accento blu.
- Account del servizio: Gmail garapronta@gmail.com, GitHub "GARAPRONTA", Brevo (email), server Aruba (VPS).
- Documento di riferimento: "GaraPronta — punto della situazione e piano per la miniera d'oro", https://claude.ai/artifact/XA6fnWtaSYLYhsXmrtB8Sy

## Come è andata l'ultima mattina (26/11, gare del 25/11)
- 33 gare di lavori trovate.
- 15 documenti letti; 11 senza file; 4 bloccate (403); 2 in timeout; 1 con scansioni.
- 15 resoconti scritti, tutti con la descrizione "Cosa si fa" in 3-4 righe e 14 con le lavorazioni.
- Email inviate alle 07:11.

## Novità del 28 novembre
- **Resoconti di Claude SPENTI** (decisione di Pierfranco: consumano crediti Claude e non ci sono ancora iscritti veri). Le due attività programmate (mattino 07:03 e sera 23:13) sono disattivate, non cancellate: si riaccendono quando il servizio è affinato e si parte. Il resto del giro (dati, documenti, schede, email di prova) continua senza usare crediti Claude.
- **Copertura documenti dal 46% al 64%** (123 gare su 191 dal 20 al 27/11), 69% sulle gare pubbliche. Fatto con lettori migliori, senza aggirare nessuna protezione:
  - START Toscana via API dal server italiano (tutte le gare START ora lette);
  - browser "come una persona": scelta cookie più riservata, link scaricati nella stessa visita, clic sui file per Sintel e SardegnaCAT;
  - link in base64 dei portali trasparenza JCityGov;
  - testo da Word, OpenOffice e RTF senza LibreOffice;
  - OCR italiano per i PDF scansionati;
  - gare a inviti riconosciute (12 gare): scheda e documenti visibili solo agli invitati, e la scheda web lo spiega.
- **Cosa resta fuori:**
  - Traspare (circa 10) e MEPA (5): bloccano i programmi, serve l'autorizzazione (email già scritte);
  - link dell'ente alla home di ARIA/Sintel (circa 6): si può cercare la gara per CIG;
  - JAGGAER di Anas, Acea e FS (5): errori 500;
  - Maggioli che non risponde (5).

## Cosa funziona oggi (dettagli nei file 02 e 03)
- Lettura quotidiana di tutte le gare di lavori d'Italia (circa 26-40 al giorno), con documenti, computo, resoconto e scheda web.
- Email personalizzata per regione, categorie e classifica SOA, con ribassi, margine, partner, enti da seguire, esiti e affidamenti diretti.
- Giro serale (21:47 e 23:13) più giro del mattino, attivo dal 26/11.
- Prova con 100 imprese finte: 100 email in 3 secondi. Il servizio regge 50-100 imprese senza modifiche.

## Cosa manca per incassare (tocca a Pierfranco)
- [ ] Comprare il dominio garapronta.it
- [ ] Account Instagram e TikTok @garapronta
- [ ] Account pubblicitario Meta
- [ ] Commercialista: partita IVA e controllo dell'informativa privacy
- [ ] Stripe, quando c'è la partita IVA
- Due email già scritte per chiedere l'accesso a Traspare e Consip (MEPA), non inviate: per ora si è scelto il solo link.

## Prossimo lavoro tecnico deciso
0. **Obiettivo di Pierfranco (28/11): il massimo delle gare con i documenti, "neanche il 90, il massimo".** Misura su 23 giorni lavorativi (635 gare): dal 59% al 68% (71% sulle gare pubbliche) al 29/11. Giorno per giorno oscilla tra il 52% e l'88% sulle pubbliche, media ~70%, perché dipende da quali piattaforme pubblicano quel giorno (vedi copertura_giornaliera.csv). Pierfranco vuole il massimo. Verificato con le fonti ufficiali: non esiste un sito pubblico unico con i documenti; la fonte è la piattaforma di ogni gara, e per legge l'ANAC pubblica solo l'avviso con il link. Il tetto senza Traspare e MEPA è circa l'87%: per l'80% servono o le autorizzazioni Traspare/Consip (55 gare, quasi 9 punti) o lettori dedicati per circa 110 gare della coda lunga. Fatto il 28/11:
   - giro TED (indirizzo dei documenti dall'avviso europeo);
   - ricerca della gara per CIG o titolo quando il link porta alla home;
   - Chrome quando la risposta è negata o il certificato non si verifica con urllib, con download tramite la rete di Chrome: Maggioli Bari e Tivoli ora funzionano;
   - lettore SITAT Toscana;
   - link JAGGAER (DownloadProxy);
   - riprova automatica per 7 giorni;
   - rapporto automatico in 09_COPERTURA.md.

   Ancora aperti:
   - JAGGAER (Anas, FS, Invitalia, AGI, FVG, Giubileo: circa 25 gare): rispondono 500 al nostro programma, che si dichiara come GaraPronta. Non ci si traveste da browser normale;
   - aggiunti il 28/11 sera: Sintel per CIG (ricerca pubblica), Roma SUAFF (API, download da completare), .doc con antiword;
   - Sintel e ARIA quando il link porta alla home;
   - net4market/albofornitori;
   - Traspare (34) e MEPA (21): bloccano i programmi, serve l'autorizzazione; le email sono scritte e aspettano il sì di Pierfranco per partire.
1. **"Gare prima che escano" = LAVORI IN ARRIVO (costruito il 29/11 sera).** Fonte scelta: **OpenCUP** (CC-BY, nazionale, aggiornato ogni mese intorno al 15) invece dei programmi triennali, che sul portale MIT si consultano solo dall'app web (nessun open data scaricabile trovato; da riprovare col browser). Ogni lavoro pubblico riceve il CUP prima della gara, quindi CUP di lavori attivo, ≥150.000 €, generato negli ultimi 30 mesi e senza CIG di lavori su ANAC (dataset "cup" CIG-CUP, 7,2 milioni di coppie) = lavoro in arrivo. Probabilità di gara entro 12 mesi misurata sullo storico 2023-2026 per fascia d'importo ed età del CUP. Pagine g/arrivo/ (Italia, regioni, province) con filtri per categoria e provincia, blocco "Lavori in arrivo" nell'email del lunedì, avviso "Era tra i lavori in arrivo da …" sulle gare che escono. Workflow arrivo.yml il 18 di ogni mese. Primi numeri (29/11): 504.000 CUP di lavori dal 2022; dei finanziati dal 2023 (≥150.000 €) il 25% va in gara entro 12 mesi, il 35% entro 24; con progettazione già affidata 46% entro 12 mesi. In elenco 93.251 lavori senza gara (4.202 esclusi perché probabilmente già in gara: stesso ente, importo e parole simili). I CIG ANAC scaricabili arrivano al 31/12/2025 (i file 2026 non si scaricano): per il 2026 usiamo i nostri avvisi PVL (152.566 gare di lavori) uniti al dataset CIG-CUP, che copre il 41% delle gare 2026. Ancora da fare: programmi triennali (CUI, livello di progettazione, anno previsto) come seconda fonte; capire perché i CIG 2026 non si scaricano.
2. Prezzari mancanti: Toscana e Veneto (esportazioni dentro le loro web app), Trento, Valle d'Aosta, e quelli solo in PDF (Bolzano, Molise, Liguria, Basilicata, Calabria).
3. Usare il "quadro d'incidenza della manodopera" per la quota non ribassabile nel calcolo del margine.
4. Rapporto mensile per l'impresa: "sei iscritto a X enti su Y".
5. Fasi successive della visione: ufficio gare (bozze DGUE), commissioni sulle cauzioni, dati per i fornitori di materiali.

## Impresa di prova
- **Codimar Srl**: Abruzzo e Lazio; categorie OG3, OG8-III, OS21, OS12-B.
- In un anno ci sono 64 gare utili in Abruzzo e Lazio, 323 aggiungendo le regioni confinanti.
- Gare usate come esempi:
  - Teramo, CIG BDEB9D9F6E, OS21, 161.470 €;
  - Fossalto, CIG BDEA12F4F7, Unione dei Comuni Sorgenti del Biferno.


## Aggiornamento 23/12/2026
- Il sito pubblica solo index, prezzi, privacy, segui, dati/ e g/ (vedi `_config.yml`; tolto `.nojekyll`). Il resto resta nel repo ma non online.
- Una nuova cartella interna va aggiunta a `exclude` in `_config.yml`.
- Quando c'è il dominio garapronta.it: spostare tutto su un hosting adatto a un'attività commerciale.
- Iscritti veri: nessuno. Codimar è l'unico profilo, di prova.

## Aggiornamento 24/12/2026
- Le gare si leggono con il piano Claude, non più con le API a consumo (credito finito): procedura in `pipeline/LETTURA_PIANO.md`, due attività programmate (notte e mattina). Motore in `pipeline/motore_analisi.txt`.
- L'email parte quando l'attività del mattino pubblica `resoconti/AAAA/MM/GG.mattino`; altrimenti dal paracadute delle 8:37 (in pratica 9:10-9:40).
- Con molti abbonati paganti va rivalutata l'API: il piano ha un limite d'uso.

## Aggiornamento 24/12/2026, sera
- Schede d'esempio fuori da Lazio e Abruzzo, lette per intero col piano: BE5269568B San Donato Milanese, BE3F94F827 INPS Treviso, BE1CA3558B Cotignola, BE4F67B4B6 Bagnacavallo, BE5994B024 Porto di Ravenna, BE5D98D71A Aradeo.
- Consumo misurato: circa 1 milione di token a gara (tutti gli agenti sommati), 6 gare in circa 25 minuti lavorando in parallelo.
- Corretto: file di Google Drive oltre 100 MB, link cloud spezzati a fine riga, progetto non sceso segnalato come mancante.

## 25/12/2026 · Tre settori: lavori edili, impianti e manutenzioni, servizi tecnici
- `pipeline/settori.py`: riconosce il settore (CPV per gare e indagini, regole severe sul testo per gli affidamenti diretti, categorie SOA impiantistiche per i lavori), le specialità, la regione, la fine dei contratti scritta dall'ente, gli ID opere.
- `pipeline/pag_settori.py`: scheda web ed email dei due settori nuovi. `tools/settori_indice.py`: indice degli enti, esiti e contratti in scadenza (ogni 7 giorni). `tools/settori_aperte.py schede | prova "Settore" "Regioni"`.
- Iscritti Brevo: attributo SETTORE uguale al nome del settore; SPECIALITA facoltativo, separato da ";". Con LIVE=0 non parte nulla ai non "+test".
- Documenti: `documenti.py` scarica anche le gare di questi settori. La lettura completa con il piano è adattata (tools/istruzioni_settori.py, pipeline/pag_letto.py) e provata su ASL Avezzano BE68638493 e Rai BE5442C1A3. Iscritto di un settore nuovo: `"settore"` in pipeline/abbonati.json, poi entra da solo in documenti, controlli e lettura notturna.
- Pagine con "non sono un robot": non si aggirano; `verifica_manuale` nel rapporto e avviso con il link nella scheda.

