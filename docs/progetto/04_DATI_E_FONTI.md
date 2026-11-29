# GaraPronta — dati e fonti

## Fonti in uso
| Fonte | Cosa dà | Come si prende |
|---|---|---|
| ANAC Piattaforma Pubblicità Legale (PVL), API | Avvisi del giorno: bandi, inviti, indagini, affidamenti diretti, esiti, elenchi, preinformazioni, rettifiche | Da GitHub, ogni giorno |
| ANAC open data, licenza CC BY-SA 4.0 | cig 2023-2025 mensili, aggiudicazioni (4,86 milioni di righe), aggiudicatari (5,4 milioni), categorie-opera (12,2 milioni), attestazioni-soa-v2, stazioni-appaltanti | Solo dal VPS italiano (gli IP esteri sono bloccati), ogni 3 del mese |
| Piattaforme degli enti | Bando, disciplinare, allegati, progetto | documenti.py da GitHub, poi dal VPS per le gare fallite |
| Prezzari regionali | Prezzi delle voci per l'analisi del computo | prezzari.yml; formati Excel, CSV, ODS, XML SIX, XML EASY |

Dataset ANAC disponibili ma non ancora usati: partecipanti, lavorazioni, quadro-economico, OCDS.

## Prezzari indicizzati
- 12 regioni indicizzate.
- Anno forzato dove serve: Sicilia 2024, Lazio 2023, Umbria 2025.
- Il formato XML EASY è comune a Campania, Piemonte, Sardegna e Toscana.
- Si tiene un prezzario solo se ha almeno 1.000 voci.
- Mancano: Toscana e Veneto (esportazioni dentro le web app), Trento (elencoprezzi2026.provincia.tn.it), Valle d'Aosta (formato Excel da sistemare), e quelli solo in PDF (Bolzano, Molise, Liguria, Basilicata, Calabria).

## Indici costruiti sul VPS (cartella indici/)
- **ribassi.json.gz:** mediane dei ribassi per ente, provincia, regione, Italia e "simili" (21.646 chiavi).
- **enti.json.gz e mappa_enti.json.gz:** chi affida cosa, quanto spesso, a quante imprese.
- **partner.json.gz:** 35.447 imprese con SOA valida (stato PUBBLICO).
- **enti_web.json.gz:** piattaforma ed elenchi di ogni ente.

## I numeri del mercato (12 mesi, novembre 2025 - ottobre 2026)
- 1.057.681 avvisi sulla PVL.
- Lavori affidati senza gara: 120.622, circa 4,8 miliardi €, valore tipico 23.484 €.
- Servizi e forniture affidati senza gara: 521.031 servizi e 248.369 forniture.
- Bandi di lavori: 5.986. Indagini di mercato: 17.510, di cui 3.787 di lavori.
- Imprese diverse che hanno lavorato con la PA: 259.622. Enti che hanno pubblicato: 23.043.
- Ribasso tipico che vince nei lavori: 14,7% (OG1 13,0%, OG3 14,6%, OG8 19,2%).
- Picco a dicembre: 18.976 lavori affidati.
- Il 24/11/2026: 4.708 affidamenti diretti, di cui 685 di lavori.
- Ogni giorno escono circa 26-40 gare di lavori, tra bandi e indagini.

## Concorrenti
- InfoAppalti, da 250 € l'anno.
- SIGAP, 0,79 € al giorno.
- Infobandi, da 38 a 100 € al mese.
- AppaltoChiaro, concorrente diretto.

## Lavori in arrivo (dal 29/11)
- **OpenCUP** (Dipartimento programmazione economica, CC-BY): file per area geografica (Isole, Nord-Est, Nord-Ovest, Centro, Sud), CSV ";" con 90 colonne, una riga per CUP e comune, aggiornati intorno al 15 di ogni mese. Pagine: https://www.opencup.gov.it/portale/web/opencup/dettaglio-opendata-<area>. Colonne usate: CUP, descrizioni, STATO_PROGETTO, COSTO_PROGETTO, REGIONE/SIGLA_PROVINCIA/COMUNE, SOGGETTO_TITOLARE + CF, TIPOLOGIA/SETTORE/SOTTOSETTORE/CATEGORIA_INTERVENTO, DATA_GENERAZIONE_CUP ("18-JAN-2011"), COPERTURA_FINANZIARIA. Lavori pubblici = CODICE_NATURA_INTERVENTO "03". Solo nelle Isole: 8.576 CUP di lavori generati nel 2025, 4.741 nel 2026.
- **ANAC dataset "cup"** (cup/filesystem/cup_csv.zip, solo dal server italiano): coppie CIG;CUP, 7,2 milioni di righe. Unito ai CIG mensili 2023-2026 dice quando un CUP è diventato gara di lavori (e se prima c'è stata una gara di progettazione, CPV 71).
- **Programmi triennali** (CUI, schede D/E): si pubblicano sul Servizio Contratti Pubblici del MIT, consultazione pubblica dentro un'app web; open data non trovato; dati.mit.gov.it rispondeva 503 il 29/11; le pagine /it/ del sito SCP rispondono 404 al nostro programma. Da riprovare col browser.
- **Preinformazioni:** avvisi PVL "AVVISI_DI_PRE-INFORMAZIONE", già nei nostri dati.
- Regole citate nelle pagine: tra 150.000 € e 1 milione procedura negoziata con almeno 5 operatori; da 1 milione alla soglia UE (5.404.000 €) almeno 10 (art. 50 c.1 lett. c e d).

## Licenza
I dati ANAC sono CC BY-SA 4.0: va sempre citata la fonte. Se un giorno ridistribuiamo i dati grezzi, vanno con la stessa licenza.
