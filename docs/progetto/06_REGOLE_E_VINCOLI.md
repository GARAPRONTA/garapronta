# GaraPronta — regole e vincoli (sempre validi)

## LETTURA DEI DOCUMENTI — REGOLA IMPERATIVA (Pierfranco, 2/12/2026)
- **Si legge SEMPRE TUTTO di TUTTI i documenti di ogni gara, PER INTERO, dalla prima all'ultima pagina. Non si tralascia MAI nulla.**
- Vale per tutti: programma che scarica, attività notturne, agenti, Claude in chat. Nessuna lettura "per sezioni utili" al posto della lettura completa; i testi lunghi si leggono tutti, a pezzi consecutivi, fino alla fine.
- Si aprono tutte le schede/tab della pagina della gara (es. "Pubblicazioni" su DigitalPA), tutti gli archivi (zip, rar, 7z, p7m, anche annidati), tutti i link a cloud (Nextcloud, Drive, Dropbox, webmail) e si leggono anche i chiarimenti pubblicati sul portale.
- I documenti si salvano interi: bando, disciplinare, lettera d'invito, avviso, relazioni e capitolato senza tagli. Se un documento risulta salvato solo in parte ("caratteri" > lunghezza del testo) la gara resta "in verifica" (tools/controllo_certosino.py) e non arriva nessuna cifra al cliente.
- **Nessun limite al numero di file (Pierfranco, 2/12/2026 sera): se una gara ha 60 file, si leggono tutti e 60.** Si leggono tutti i formati di testo: pdf, p7m, doc/docx, rtf, odt, xls/xlsx/ods, txt, tavole grafiche comprese. Ogni documento rimasto non letto (per numero, dimensione o formato) viene segnalato dal controllo certosino e la gara resta "in verifica".
- Per ora niente OCR sulle tavole grafiche che sono solo immagini scansionate (decisione di Pierfranco, 2/12/2026): rallenterebbe le passate.
- **Cosa manca (Pierfranco, 3/12/2026):** se manca un documento citato dalla gara (es. il computo nell'elenco elaborati) ma siamo sicuri al 100% di aver letto per intero tutto quello che è pubblicato e di aver seguito tutti i link indicati, la scheda si fa comunque e dice chiaramente cosa manca. Esempio da non ripetere: Arezzo (BDF55DEFC9) sembrava senza progetto, invece il progetto era su un cloud del Comune di Cortona indicato in un file "Link Documentazione Tecnica": 111 file.
- Prima di dire che un documento "non c'è" o "è dietro login" si controlla tutta la pagina della gara: mai concludere da una sola scheda.
- Il computo deve tornare al centesimo col totale scritto nel computo stesso; altrimenti i suoi numeri non si usano.

## Sicurezza
- **Password e chiavi:** "Non mandarmi mai password o chiavi". Le chiavi (BREVO_API_KEY, VPS_PASSWORD, ecc.) le inserisce Pierfranco come segreti GitHub. Claude non le chiede, non le scrive, non le ripete. Una password incollata in chat in passato non va mai usata né ripetuta.
- **Login:** Claude non inserisce password per autenticarsi.
- **Protezioni anti-bot:** mai aggirarle (MEPA, Traspare, CAPTCHA). Il 28/11 Pierfranco ha chiesto di cambiare questa regola: non si può, è un limite di Claude in ogni chat. Si sistemano invece i lettori e si chiede l'accesso alle piattaforme. Niente flag per nascondere l'automazione, come --disable-blink-features=AutomationControlled.
- **TLS:** mai disattivare la verifica (niente `curl -k`).
- **Identità del programma:** lo user-agent dichiara "GaraPronta". Non lo si cambia per sembrare un browser normale quando un sito rifiuta il programma (28/11, caso JAGGAER).
- **Workflow:** niente workflow che eseguono script arbitrari passati come input; solo script fissi nel repository.

## Crediti Claude
- I resoconti automatici (attività programmate) restano SPENTI finché il servizio non è affinato e non ci sono iscritti: decisione di Pierfranco del 28/11. Non riaccenderli senza il suo ok.

## Email e clienti
- LIVE=0: le email vanno solo agli indirizzi +test finché non ci sono dominio e partita IVA. Prima di passare a LIVE=1 serve l'ok di Pierfranco.
- Niente email a freddo e niente marketing non richiesto.
- Le email non partono di notte: il blocco va dalle 14 alle 5.

## Contenuti
- **Nomi delle imprese:** compaiono ovunque, anche le ditte individuali (decisione di Pierfranco: "sono pur sempre pubbliche"). Rimozione su richiesta tramite pipeline/rimozioni.txt. L'informativa privacy lo spiega.
- **Resoconti di gara:**
  - solo fatti presenti nei documenti, ogni punto con la fonte;
  - "Non indicato nei documenti" quando manca qualcosa;
  - mai importi, date o requisiti inventati;
  - l'unico calcolo ammesso è la quota delle lavorazioni sul computo e l'arrotondamento delle quantità.
- **Ribassi e margini:** sono dati di mercato e stime, non consigli d'offerta.
- **Dati ANAC:** attribuzione CC BY-SA 4.0 in ogni email.

## Come lavorare con Pierfranco
- Parlare semplice, in italiano. Poca teoria, risultati concreti, numeri veri.
- Ragionare da capo azienda e "da miniera d'oro": ambizione, ma con i conti.
- Prima di costruire una cosa grossa, studiare le fonti e portare i numeri.
- Quando dice "vai", "fai tutto" o "perfetto", si esegue senza fare altre domande.
- Avvisare quando una cosa importante è pronta, senza raccontare ogni passaggio.
- Le cose che costano tempo a Pierfranco vanno ridotte al minimo: lui fa solo account e video.

## Controllo a mano quando i dati mancano (decisione di Pierfranco, 19/12/2026)
- Quando i dati di una gara sono incompleti (documenti non trovati, "riservata agli invitati", portale bloccato, link alla home, scadenza o stato non letti) si fa SUBITO un controllo a mano sul sito dell'ente, senza chiedere il permesso.
- Il risultato va in abbonati/controllo_manuale.json (data, link della pagina, cosa si è visto) e compare in testa alla scheda (tools/abbonati.py → note_manuali).
- Caso che ha fatto nascere la regola: Cappelle sul Tavo (BE48E4DBEC) segnata "riservata agli invitati" ma con documenti pubblici e gara ANNULLATA sul portale; Anas DG 57/26 (BE4FD6AD7A) "nessun file" ma 45 allegati pubblici.
- Corretti nel programma: stato "Annullato/Revocato/..." letto anche sulle pagine TuttoGare/ASMECOMM; le gare "riservate" si riprovano ogni giorno per 7 giorni.
- Automatico dal 19/12/2026 (gira da solo ogni notte, zero crediti Claude):
  1. le gare "riservate agli invitati" ripassano dal server italiano con Chrome e dalla riprova dei 7 giorni;
  2. home di un portale JAGGAER (Anas, Acea, FS...): Chrome apre l'elenco pubblico "Gare in corso" e cerca la gara per codice
     dell'ente nel titolo (es. "DG 57/26") o per parole del titolo, poi scarica gli allegati pubblici;
  3. lo stato "Annullato/Revocato/..." si legge anche sulle pagine TuttoGare/ASMECOMM: la scheda prende la fascia rossa;
  4. quello che resta incompleto finisce in abbonati/da_guardare.json: l'elenco breve da guardare a mano.
- Il programma si presenta sempre come GaraPronta (nessun travestimento): se un portale lo rifiuta, non si forza.

## Ribassi: gare di confronto "più vicine e più uguali" (decisione di Pierfranco, 19/12/2026)
- Le gare di confronto devono avere la STESSA categoria SOA prevalente ed essere il più vicine possibile in km, non solo nella
  stessa regione (una gara di Pescara non si confronta con Scurcola Marsicana solo perché sono entrambe in Abruzzo).
- Fatto in pipeline/ribassi.py (distanza tra comuni da indici/comuni_coord.json). Verificato sullo storico prima di adottarlo
  (tools/test_ribassi/vicine.py): leggermente più preciso del metodo precedente.
- (19/12/2026, seconda parte) Il numero centrale del ribasso viene dal MODELLO (indici/modello_ribassi.pkl, tools/test_ribassi/addestra.py)
  dove nella verifica è più vicino alla realtà; per le aperte al prezzo più basso restano le gemelle (1,98 contro 2,22 punti).
  Verifica su 1.207 gare del secondo semestre 2025 mai viste: errore medio 6,44 (gemelle) -> 5,84 (modello).
  Intervallo "8 volte su 10" tarato con calibrazione conforme: copertura misurata 80,0%.
- La categoria PREVALENTE si prende dai documenti di gara quando c'è (tools/soglia_anomalia.py): la vecchia regola "la prima OG"
  sbagliava in 74 gare su 386 (19%), es. Pescara Lungomare: prevalente OS24, non OG10.
- Esclusione automatica e metodo della soglia di anomalia (A/B/C, sconto di riferimento del metodo C) si leggono dai documenti
  (indici/soglia_anomalia.json) e vanno in scheda; si conservano per unirli agli esiti ANAC e insegnarli al modello.
- JAGGAER (Anas e simili), studiato a mano il 19/12/2026: il link diretto alla gara risponde 401, si entra dall'elenco "Gare in
  corso" nella stessa visita; gli allegati sono 10 per pagina (detail.si?inReloadForPaging=true&currentPageNumber=N, oltre
  l'ultima pagina si ripete l'ultima); si scaricano con i link DownloadProxy nella stessa visita. Codice: documenti._jaggaer_allegati.

## 20/12/2026 · JAGGAER e criterio di aggiudicazione
- JAGGAER Anas: scaricando 45 allegati di fila il portale risponde 429 (troppe richieste) e poi 401. Si scarica con 1,5 s di pausa e, su 429/401/503, si aspetta (Retry-After o 20-60 s) e si riprova fino a 3 volte. I lotti della stessa gara scaricano gli allegati una volta sola. I file non scaricati finiscono per nome nella traccia.
- JAGGAER gruppo Acea (procurement-gruppoacea.app.jaggaer.com, gare "ns"): gli allegati si scaricano solo da registrati. Si scaricano i riepiloghi pubblici di ogni lotto (PDF: stato, chiusura, strategia di aggiudicazione, elenco allegati) e si annotano i nomi degli allegati riservati. Le gare Areti "AFF" non sono negli elenchi pubblici (riservate agli invitati).
- Criterio di aggiudicazione dai documenti: le frasi che lo dichiarano pesano 3, gli indizi 1-2 (art. 108 c.3, esclusione automatica, commissione giudicatrice, punteggio tecnico...); apostrofi tipografici normalizzati; se i documenti che regolano la gara non lo dicono, si guardano gli altri con soglia più alta. Banco di prova: 112 gare con criterio letto per intero (tools/test_criterio): 109 giuste.

## 21/12/2026 · Niente spese generali nostre
- Spese generali e utile sono dati dell'impresa: GaraPronta non li ipotizza da nessuna parte (scheda, email, pagina prezzari). Il riquadro "Fino a che ribasso conviene" è sostituito da "Prima di decidere il ribasso": solo fatti dai documenti (quota manodopera scorporata dal ribasso ex art. 41 c.14, prezzi del progetto rispetto al prezzario in vigore). Dove fermarsi lo decide l'impresa.

## 21/12/2026 · Curva "a questo ribasso vinci X volte su 100"
- Nella scheda solo probabilità dallo storico (gare gemelle), mai costi o margini dell'impresa.
- Con esclusione automatica e almeno 5 offerte la probabilità passa dalla distanza soglia-vincitore misurata su 264 gare
  vere verificate (soglia pubblicata + esito ANAC coerente) e dalla taratura sullo storico (tools/test_curva/LEGGIMI.md).
- Se i documenti non dicono se c'è l'esclusione automatica: due colonne, mai una scelta inventata.
- Raccolta soglie: solo pagine pubbliche, 1 s di pausa, il programma si presenta come GaraPronta.

## 21/12/2026 · Gare a inviti e programmi triennali
- Gare a inviti: si leggono solo elenchi pubblici senza verifiche anti-bot (famiglia TuttoGare/ASMECOMM, table.php). Acquisti Telematici (Digital PA) risponde con una pagina di verifica: esclusa, non si aggira. Maggioli PortaleAppalti non mostra le negoziate e ha un captcha nella ricerca: escluso.
- Programmi triennali: consultazione pubblica MIT (WSConsultProg), una richiesta ogni 0,4 s. Costo dell'intervento = come nella scheda D (risorse + spese già sostenute). Livelli di progettazione solo dalla tabella E.2 (codici 1, 2, 4, 5); il codice 3 non ha etichetta e non si mostra.
- Certificati: per i siti con catena Sectigo incompleta si aggiungono intermedio e radice pubblici (tools/ca), mai disattivare la verifica.

## 21/12/2026 sera · Ribassi: solo dati, niente consigli
- Pierfranco: "non posso dire ribasso consigliato o ribasso per vincere". Nella scheda e nell'email niente "Ribasso consigliato",
  niente "vinci X volte su 100" (MOSTRA_CURVA = False, codice conservato). Si danno i dati: "Ribasso nelle gare simili" =
  ribasso CENTRALE (mediana) delle 10 gare già aggiudicate più simili, elencate sotto con ribasso, offerte e vincitore,
  così l'impresa lo verifica riga per riga. Niente modello nel numero mostrato (USA_MODELLO = False).
- Backtest senza guardare il futuro (tools/test_ribassi/backtest_v2.py + ml_v2.py, RISULTATI_V2.md): per ogni gara solo le gare
  aggiudicate prima della sua pubblicazione; scelta sul 1o semestre 2025, verdetto sul 2o semestre 2025 (3.806 gare).

## 22/12/2026 · Disegno della sezione ribasso (pipeline/pag_ribasso.py)
- Ordine fisso: numero grande, distribuzione, riquadri, gare una per una (5 in vista, le altre con un tocco), "Da sapere prima di offrire",
  "Chi vince", affidabilità e metodo in piccolo. Solo dati, nessuna parola che consiglia.
- Puntini: scala uguale per tutte le schede (0-40%, 0-60% se serve), altrimenti gare sparse e gare ammucchiate sembrano uguali.
- Barre per numero di offerte solo nelle negoziate e solo se il ribasso sale davvero (funzione sale()); se no i puntini.
- Se metà delle gare è più larga di 8 punti: avviso "Ribassi molto diversi tra loro".
- Titoli delle gare: dal testo ANAC intero, tolta la formula burocratica; "Impresa inesistente" (dato ANAC mancante) non si mostra.

### 22/12/2026 mattina · Secondo disegno (approvato, sostituisce puntini, riquadri e riquadro giallo)
- Etichetta: distanza fra il 25° e il 75° percentile delle gare elencate: fino a 2 punti "molto vicini", fino a 8 "abbastanza vicini", oltre "molto diversi".
- Se "molto diversi" il numero grande è la forchetta minimo-massimo; la media (o il valore centrale) sta nella frase sotto.
- Barra unica 0-40% (0-60% se serve) al posto dei puntini impilati. 4 gare in vista, le altre con un tocco. Fatti e "Chi vince" in righe da toccare.
- Sempre visibile: "Dati ANAC del passato, non una previsione" e, dove l'errore medio supera 5 punti, "In questo tipo di gara il dato è poco preciso".
