# Controllo computo/progetto, fase 2 (istruzioni per l'attività notturna)

> **REGOLA IMPERATIVA (2/12/2026): leggi SEMPRE TUTTO di TUTTI i documenti della gara, PER INTERO, dalla prima all'ultima pagina. Non tralasciare MAI nulla: niente documenti saltati, niente testi letti a metà, niente "sezioni utili" al posto della lettura completa. Se un documento è salvato solo in parte ("caratteri" > lunghezza del testo) non scrivere nulla per quella gara.**
>
> **COSA MANCA (3/12/2026): se il controllo certosino dà la gara "certa" ma con "non_pubblicati" (un documento citato dalla gara che l'ente non ha pubblicato), e TUTTI i documenti pubblicati sono stati letti per intero e TUTTI i link indicati nei documenti (pagine dell'ente, cloud) sono stati seguiti, il resoconto si scrive lo stesso: la scheda dice in chiaro cosa manca (sezione "📄 Cosa manca"). Mai scrivere "non pubblicato" senza aver seguito i link: se un documento indica dove scaricare la documentazione, prima la si scarica e la si legge.**


La fase 1 (pipeline/coerenza.py, senza intelligenza artificiale) confronta già i numeri delle tabelle: totali di computo,
bando e quadro economico, sicurezza, manodopera, prezzi dell'elenco prezzi, categorie evidenti. Non ripeterla.
La fase 2 legge le PAROLE: relazione tecnica e illustrativa, capitolato speciale (parte I e II), disciplinare, e le
descrizioni delle voci del computo, e cerca dove il progetto descrive una cosa e il computo ne paga un'altra.

Input: `testi/AAAA/MM/GG/<CIG>/testi.json.gz` e `testi/AAAA/MM/GG/<CIG>/computo.json.gz` (liste di {nome, tipo, testo}).
Output: `coerenza2/AAAA/MM/GG.json` = { "<CIG>": {"ok": [...], "chiarire": [...]} }. Esempio: `coerenza2/2026/11/24.json`.

## Cosa cercare (solo questo)
1. **Lavorazioni descritte ma non pagate**: relazione o capitolato prevedono un lavoro preciso (rinterri, drenaggi,
   smaltimenti, segnaletica provvisoria, prove, rilievi, allacci, ripristini, ponteggi) e nel computo non c'è nessuna voce.
2. **Materiali o prestazioni diversi**: classe del calcestruzzo, spessori, diametri, tipo di rete, tipo di pietra o di
   finitura, classe delle barriere: la relazione/il capitolato dicono una cosa e la descrizione della voce del computo un'altra.
3. **Quantità diverse sulla stessa lavorazione**: solo se la frase della relazione parla CHIARAMENTE della stessa opera
   (stessa superficie, stesso muro, stessa strada) e la differenza è oltre il 20%. Verifica con i conti (es. 0,40 × 1,30 × 25 m).
4. **Pagato due volte**: una voce dice che comprende un lavoro (es. "compresa l'iniezione") e un'altra voce lo paga di nuovo.
5. **Categorie SOA**: lavorazioni di una categoria specialistica oltre il 10% dell'importo non indicate nel bando.
6. **Tempi**: durata diversa tra disciplinare, capitolato e relazione/cronoprogramma (se scritti a testo).
Non segnalare refusi, numerazioni, questioni di forma, scelte progettuali discutibili, o cose che non cambiano il costo o la gara.

## Formato
- "chiarire": max 5 per gara, i più importanti per i soldi. Ognuno:
  {"titolo": breve e concreto (max 70 caratteri, può essere una domanda),
   "dettaglio": 2-3 frasi con i numeri (quantità, prezzo, importo della voce) e perché conta per l'impresa,
   "domanda": la domanda di chiarimento pronta da mandare all'ente, formale, con il codice della voce,
   "citazioni": [{"doc": nome del documento come appare nel campo nome (es. "C.01 Relazione tecnica", "D.02 Computo metrico",
                  "G.01.1 Capitolato speciale"), "dove": "Relazione tecnica, §16.1" (o voce del computo), "testo": frase COPIATA ESATTA}],
   "assente_nel_computo": ["parola"] solo per il caso 1: radici di parole che NON devono comparire nel computo (es. "rinterr")}
- "ok": 2-5 verifiche superate e utili da sapere, con le stesse "citazioni" (es. stessa classe di calcestruzzo, stessa superficie).

## Regole che non si discutono
- Ogni citazione va COPIATA dal testo del documento, parola per parola (bastano 4-15 parole distintive). Il programma
  (coerenza.verifica_fase2) cerca ogni citazione nel documento indicato: se non la trova, il punto viene SCARTATO.
  Le "assenze" vengono controllate sul computo: se la parola c'è, il punto viene scartato.
- Almeno due citazioni per ogni punto da chiarire: una dal progetto (relazione/capitolato) e una dal computo, oppure due
  dal computo per il caso 4. Per il caso 1 basta il progetto + "assente_nel_computo".
- Solo fatti dei documenti. Niente "errore": è sempre "da chiarire". Se non trovi niente di solido, scrivi solo gli "ok".
- Gare senza computo leggibile o senza relazione/capitolato: salta.
- Prima di salvare, esegui il controllo `python3 tools/verifica_coerenza2.py coerenza2/AAAA/MM/GG.json` e correggi (o togli) i punti marcati SCARTA.
