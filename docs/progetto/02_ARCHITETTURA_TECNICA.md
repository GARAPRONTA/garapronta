# GaraPronta — architettura tecnica

## Dove sta tutto
- **Repository:** GitHub GARAPRONTA/garapronta, ramo main. Contiene codice, dati quotidiani, resoconti e sito.
- **Sito:** GitHub Pages, https://garapronta.github.io/garapronta/. Pagine: index.html (iscrizione), privacy.html, segui.html (conferma "segui ente"), prezzi.html (ricerca nei prezzari), g/CIG.html (una scheda per gara, non indicizzata), mappe degli enti.
- **Server italiano:** VPS Aruba, 3,99 € al mese. Serve perché ANAC open data e molte piattaforme degli enti bloccano gli IP esteri di GitHub. Accesso via sshpass dalle GitHub Actions con i segreti VPS_HOST e VPS_PASSWORD. Sopra gira DuckDB.
- **Email:** Brevo, lista 5, mittente garapronta@gmail.com. Il piano gratuito arriva a 300 email al giorno.
- **Segreti GitHub** (li inserisce solo Pierfranco): BREVO_API_KEY, VPS_HOST, VPS_PASSWORD, APIFY_TOKEN (Apify ormai spento, credito finito).

## Il giro di ogni giorno (ora italiana)
| Ora | Chi | Cosa |
|---|---|---|
| 21:47 | GitHub, giornaliera.yml | Scarica dalla PVL ANAC gli avvisi del giorno stesso (data/AAAA/MM/GG.json.gz) |
| subito dopo | GitHub, documenti.yml (parte dopo giornaliera) | Scarica e legge i documenti di tutte le gare di lavori; se una piattaforma blocca, riprova dal VPS; scrive testi/AAAA/MM/GG/ e il file giro_sera |
| 23:13 | Attività programmata Claude "resoconti della sera" (SPENTA dal 28/11) | Scrive resoconti/AAAA/MM/GG.json; sopra le 8 gare divide il lavoro tra più agenti |
| 06:07 | GitHub, giornaliera.yml | Scarica gli avvisi completi di ieri |
| subito dopo | documenti.yml | Legge solo le gare nuove o fallite la sera; scrive il file giro_mattina |
| 07:03 | Attività programmata Claude "resoconti del mattino" (SPENTA dal 28/11) | Aggiunge solo i CIG mancanti e scrive sempre resoconti/AAAA/MM/GG.mattino |
| al push dei resoconti | GitHub, invio.yml | Pubblica le schede web e manda le email; poi scrive il segnaposto inviati/AAAA-MM-GG |
| 08:37 | invio.yml | Invio di riserva, se i resoconti non sono arrivati |

- **Orari GitHub:** i cron di GitHub sono in UTC e partono spesso con circa un'ora di ritardo.
- **Invio notturno bloccato:** un push dei resoconti tra le 14 e le 5 non manda email.
- **Giorno di riferimento:** senza DATA, dalle 18 in poi gli script lavorano sul giorno stesso, prima delle 18 su ieri (funzione giorno_default).
- **Attività programmate Claude:**
  - trig_01NqxgsczGu2Xzy5KuKJH3Vp, "resoconti di gara del mattino", 07:03;
  - trig_01DM35CdNeEATTmABxzPgkU3, "resoconti di gara della sera", 23:13.

  Entrambe seguono pipeline/RESOCONTI.md.

## Altri workflow GitHub
- **banca.yml:** ogni 3 del mese. Sul VPS scarica gli open data ANAC e ricostruisce gli indici: ribassi.json.gz, enti.json.gz, mappa_enti.json.gz, partner.json.gz. Usa tools/banca_vps.py.
- **prezzari.yml:** passi cerca, scarica, indice, ispeziona, web. Costruisce l'indice dei prezzari regionali e le pagine prezzi.
- **storico.yml:** storico di 12 mesi per le statistiche regionali.
- **vps-setup.yml:** installa sul VPS p7zip-full, DuckDB e il resto.
- **diag-pagine.yml:** salva l'HTML di pagine di esempio da GitHub e dal server italiano (tools/diag_pagine.py) per capire dove stanno i documenti.
- **vps-prova.yml, vps-diagnosi.yml:** diagnosi con script fissi (tools/vps_diagnosi.py). Non si accettano script arbitrari come input.
- **vps-anac.yml, ricerca-fonti.yml, brevo-check.yml:** utilità.
- **apify-deploy.yml:** non più usato.
- Tutti fanno `git pull -q --rebase -X theirs` prima del push.

## File principali
- **pipeline/garapronta.py:** il cuore. MODE = dati / schede / invio / tutto. Variabili: DATA (gg/mm/aaaa), LIVE=1 per inviare a tutti, DRY=1 per non inviare. Funzioni:
  - profilo dell'impresa: leggi_soa() legge "OG8-III, OS21", regioni_di(), per_iscritto() fa il filtro per impresa;
  - email: email_html(), pagina_gara() per le schede g/CIG.html;
  - ribassi e margine: storico() per i ribassi su gare simili, resta()/ribasso_limite() (tabella spese generali 10-17%); requisiti_gara() → pipeline/requisiti.py (categorie, sopralluogo, chiarimenti, durata, penale, anticipazione, esclusione automatica, garanzia); concorrenza() (indice conc); blocco_partecipa() con semaforo JS (?soa=); blocco_date() con .ics;
  - computo: analisi_computo(), lavorazioni() e nome_voce();
  - partner ed enti: partner_per(), seguiti(), movimenti_enti(), sezione_enti(), pagina_mappa();
  - nomi: pubblico(), che esclude chi è in rimozioni.txt.
- **pipeline/documenti.py:** il lettore dei documenti.
  - Piattaforme e lettori: lettori.py, con Intercent e START Toscana via browser.
  - Archivi: apre zip, 7z e rar annidati, MAX_FILE 100 MB, MAX_ARCH 300 MB.
  - Link cloud: Nextcloud, Dropbox e Google Drive, con scarico fino a 250 MB.
  - Testo e salvataggio: senza_doppi() per i doppioni; spazio di testo per tipo (MAX_TESTO 900.000; disciplinare e bando interi, relazione e capitolato con quota riservata); salva computo.json.gz a parte.
  - Giri: giro sul VPS per le gare fallite; SOLO_CIG per riprovare singole gare.
- **pipeline/computo.py:** legge i computi metrici in stile PriMus (voci, quantità, prezzi), trova il prezzario usato, confronta con il prezzario in vigore (norm_cod per i codici con zeri diversi tra edizioni) e controlla i nuovi prezzi con prezzi simili (Jaccard ≥ 0,45, stessa unità).
- **pipeline/RESOCONTI.md:** regole per i resoconti scritti da Claude. Campi titolo, lavori ("Cosa si fa", 3-4 righe), lavorazioni [{cosa, quota}], punti con fonte, attenzione.
- **pipeline/rimozioni.txt:** imprese che hanno chiesto di non comparire.
- **tools/:**
  - banca_vps.py, enti_web.py (piattaforme ed elenchi per ente);
  - prezzari_cerca/scarica/indice/ispeziona/web.py, prezzi_web.py;
  - statistiche.py, fonti.py, vps_diagnosi.py, anac_vps.sh.

## Cartelle di dati nel repository
- data/AAAA/MM/GG.json.gz: avvisi PVL del giorno.
- testi/AAAA/MM/GG/: rapporto.json (esito per gara), CIG/testi.json.gz, CIG/computo.json.gz, giro_sera, giro_mattina.
- resoconti/AAAA/MM/GG.json e .mattino.
- inviati/AAAA-MM-GG: segna l'invio già fatto.
- indici/: ribassi, enti, mappa, partner, enti_web, prezzari.
- g/: schede web delle gare; g/prezzi/: prezzari per la pagina pubblica.

## Iscritti
- Contatti Brevo, lista 5. Attributi:
  - SOA: per esempio "OG 8-III, OS 21";
  - REGIONE: fino a 3, per esempio "Abruzzo, Lazio", oppure tutta Italia;
  - SETTORE;
  - ENTI ed ENTI_NO: enti seguiti ed esclusi.
- "Segui" e "smetti" funzionano con link tracciati: i clic si leggono da /smtp/statistics/events?event=clicks.

## Lavori in arrivo (29/11)
- tools/arrivo_vps.py (server italiano): scarica il dataset ANAC "cup", lo unisce ai CIG mensili già scaricati dalla banca, scrive /opt/garapronta/indici/cupcig.parquet (per CUP: primo CIG di lavori, procedura, gara di progettazione).
- tools/arrivo_build.py (GitHub Actions): scarica i 5 file OpenCUP per area, tiene i lavori dal 2022 (parquet in cache), unisce cupcig, calcola lo storico (entro 6/12/18/24 mesi per fascia, tipo di ente, progettazione affidata) e la probabilità condizionata all'età; scrive indici/arrivo/<regione>.json.gz, indici/arrivo_storico.json, indici/arrivo_visti.json.gz (CUP → primo mese segnalato). OFFLINE=1 per provarlo con dati già filtrati.
- pipeline/arrivo.py: scrivi_pagine() (MODE=arrivo → g/arrivo/index.html, g/arrivo/<regione>.html con i 600 più grandi, g/arrivo/p/<SIGLA>.html fino a 800), blocco_email(u) (lunedì, o ARRIVO=1), segnalato(cups) per l'avviso sulle gare.
- garapronta.py: estrai() salva anche "cup" dagli avvisi PVL; badge_arrivo() in email e scheda.
- .github/workflows/arrivo.yml: il 18 di ogni mese e a ogni modifica degli script.

## Archivio privato delle ditte (28/12/2026)
- server/archivio.py + server/installa.sh, installati sul VPS da .github/workflows/archivio.yml (parte a ogni modifica dei due file). Esito in server/esito.json: solo conteggi e ok/non ok.
- Dati in /var/lib/gparchivio (un file cifrato per ditta, nome casuale), chiave in /etc/gparchivio/chiave, utente di sistema gparchivio. Copia ogni notte alle 02:20 (timer systemd gparchivio-copia), se ne tengono 14, sullo STESSO server.
- Mai nel repository, nei log delle Actions o negli artifact (sono pubblici): dati delle ditte, chiave, copie.
- Non si conservano condanne, tasse, contributi, conflitti di interesse, prezzi: il programma rifiuta quei campi.
- Prima dei clienti veri: copia anche fuori dal server, chiave salvata dal titolare in un posto sicuro, accesso al server con chiave al posto della password, informativa privacy e contratto col fornitore del server.

## Busta: cosa si compila da solo (prova del 28/12/2026 su tre gare)
- tools/busta_auto.py riconosce i campi dei moduli Word dall'etichetta. Su 11 moduli di Fondi, ATER Frosinone e Castilenti: 75 campi scritti, circa 230 lasciati, 31 in sezioni di casi particolari.
- Senza la regola prudente (un dato una volta sola, mai nelle sezioni di avvalimento, RTI, titolari effettivi) scriveva dati sbagliati: la ditta al posto dell'ausiliaria, chi firma ripetuto in sei riquadri.
- Conclusione: un modulo mai visto non si può promettere compilato in automatico. Strada: regole scritte una volta per i modelli ricorrenti (la domanda del modello nazionale è in 9 gare su 35 con moduli Word) e controllo di una persona per gli altri.
- Iscrizione con la partita IVA: server/archivio.py da_pubblico() riempie nome, SOA (categorie, classifiche e, dal prossimo giro di banca_vps.py, numero, organismo, rilascio e scadenza) e lavori vinti; restano da scrivere 13 campi (7 dell'impresa, 6 di chi firma).

## Domanda del modello nazionale e iscrizione con la partita IVA (28/12/2026, pomeriggio)
- tools/modello_nazionale.py compila la domanda di partecipazione del bando tipo per l'impresa che partecipa da sola. Ogni punto è cercato dal testo, così vale per le varianti degli enti. `python3 tools/modello_nazionale.py prova` rifà i due moduli veri in prova-busta/moduli/nazionale (Fondi, Castilenti) e si ferma se uno spazio resta senza spiegazione.
- Esito sui due moduli, ditta inventata: Fondi 13 dati + 14 scelte, Castilenti 12 + 14; restano al titolare la data (o il lotto) e i punti "dipende dal disciplinare" (6 e 10), evidenziati in giallo per il controllo di una persona. Le sezioni di raggruppamenti, consorzi, reti, avvalimento, concordato non si toccano.
- Regole fissate: 30% e 50% di riduzione della garanzia non si sommano (nota del modello); IBAN e conti mai scritti da noi; la fascia dei dipendenti segue il numero in archivio; le alternative non scelte si barrano.
- prova-iscrizione/ è la pagina di iscrizione con la sola partita IVA: legge g/imp, mostra SOA e lavori vinti, chiede i 13 dati che non sono pubblici (più i 4 dell'attestazione finché "att" non è nei profili). I dati restano nel browser.
- Da fare: portare queste regole nella pagina (oggi girano sul computer), collegare iscrizione e busta all'archivio del server.

## Logo (28/12/2026)
- Simbolo: G ad anello (raggio 20, spessore 8, apertura di 45°) con il punto blu #007aff al centro (raggio 8); nome in Inter 650. File in logo/ (SVG, PNG, icone del sito).
- Pagine: costanti LOGO e ICONE in pipeline/garapronta.py (ripetute in arrivo.py e inviti.py); email: LOGO_EMAIL, immagine logo/simbolo-88.png perché le email non mostrano gli SVG.

## Modello nazionale dentro la pagina (28/12/2026, sera)
- prova-busta/nazionale.html: 10 passi di domande, poi scarica la domanda Word compilata (Fondi o Castilenti, ditta inventata). Tutto nel browser.
- prova-busta/nazionale.js è la copia in JavaScript di tools/modello_nazionale.py. `python3 tools/prova_nazionale_pagina.py` confronta i due risultati paragrafo per paragrafo (testi, blu, giallo, barrato) su 2 moduli × 3 serie di risposte: devono essere identici e senza spazi "resta". Ogni regola nuova va scritta in tutti e due i file e poi si rilancia la prova.

## Acquisti Telematici (DigitalPA), 28/12/2026
- Diagnosi (tools/diag_dpa.py, esito in docs/diag/dpa.txt): dai server GitHub, presentandoci come GaraPronta, ogni indirizzo (gara, pubblicazioni, documentazione, robots.txt) risponde con una paginetta finta "200 OK" di 674 caratteri. È un rifiuto dei programmi: non si aggira.
- pipeline/documenti.py ora lo riconosce e segna la gara "bloccata (la piattaforma non risponde ai programmi)" invece di "nessun file trovato"; la strada resta il sito dell'ente.
- Stessa risposta anche dal server italiano (docs/diag/dpa_vps.txt, prova approvata dall'utente): non dipende dal paese, la piattaforma scarta i programmi. Serve il permesso scritto di DigitalPA (indirizzo del server 212.237.8.30, nome GaraPronta/1.0).

## Email del mattino corta (30/12/2026, richiesta di Pierfranco: "troppo lunga e troppe informazioni")
- Schede gara compatte (COMPATTA = True in pipeline/garapronta.py): ente, titolo, due righe di "cosa si fa", importo, esito "puoi partecipare", scadenza, una riga di ribasso (pag_ribasso.riga, stessi numeri della scheda), numero dei punti da chiarire, pulsante "Apri la scheda". Tutto il resto è nella scheda sul sito.
- Sezioni apribili: ancora aperte, i tuoi enti, chi ha vinto ieri, gare a inviti (e il lunedì programmi, mappa, lavori in arrivo) nell'email sono una riga con la freccia (apribile() + righe_apribili()). La freccia apre la "pagina di oggi" dell'iscritto, g/oggi/<codice>.html, dove ogni sezione è un riquadro che si apre. Nelle email una finestra che si apre sul posto non funziona in tutti i programmi di posta.
- Tolti dall'email i lavori affidati senza gara (riepilogo e "a chi sono andati"): restano in fondo alla pagina di oggi.
- Le scadenze della settimana stanno dopo le gare nuove, tre righe per gruppo.
- invio.yml: prima dell'invio un passo con DRY=1 scrive e pubblica le pagine di oggi, poi aspetta 90 secondi.
- Misure sull'abbonato di prova: 22/12 da 23,7 a 6,2 schermate di telefono (122 KB → 34 KB); 29/12 da 16,4 a 3,3 (76 KB → 18 KB).
- La pagina di oggi non contiene nome, email o partita IVA; il codice nell'indirizzo deriva dall'email. Il repository è pubblico: chi lo sfoglia vede le pagine, che contengono solo dati pubblici scelti per categorie e zona.
- Stesso lavoro sulle email di impianti e servizi tecnici (pipeline/pag_settori.py): schede corte (il sunto resta, in due righe), nell'email le prime 2 gare lette e i primi 3 enti vicini; il resto è una riga con la freccia. Sul profilo di prova del 29/12: studio tecnico da 19,9 a 3,5 schermate, impianti da 15,5 a 4,1. Nella pagina di oggi le gare lette restano per esteso, con sunto e analisi.
- Anteprime: g/oggi/anteprima.html (edili), anteprima-tecnici.html, anteprima-impianti.html.
