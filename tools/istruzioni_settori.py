"""Istruzioni di lettura, bozza, verifica, scheda e revisione per "Impianti e manutenzioni" e "Servizi tecnici" (dal 25/12/2026).
Partono dalle stesse istruzioni dei lavori edili (lettura per intero, citazioni esatte, nessun dato inventato) e cambiano solo quello
che cambia nel settore: i campi da cercare, a chi si parla, i punti della scheda. Se una frase di partenza cambia, qui si ferma con un errore."""
import glob, gzip, json, sys
sys.path.insert(0, "pipeline")
import settori as S

CAMPI = {
    S.TECNICI: ("importo_totale, corrispettivo_calcolo_parcella_per_ogni_prestazione_o_fase, parte_fissa_e_parte_ribassabile, prestazioni_richieste, prestazioni_opzionali, importo_dell_opera, "
                "id_opere_classi_categorie_importi, durata, tempi_di_consegna_per_fase, gruppo_di_lavoro_figure_professionali, ordini_e_abilitazioni_richieste, "
                "fatturato_o_copertura_assicurativa, servizi_analoghi, servizi_di_punta, raggruppamenti_e_giovane_professionista, subappalto, avvalimento, criterio, "
                "criteri_offerta_tecnica_punteggi, formula_punteggio_prezzo, soglia_di_sbarramento, formato_offerta_tecnica_limiti_pagine, esclusione_anomale, sopralluogo, "
                "scadenza_offerte, scadenza_quesiti, garanzie_polizze, pagamenti_anticipazione, penali, anac_bollo, bim_e_cam, condizioni_partecipazione, "
                "come_candidarsi_e_operatori_invitati, descrizione_dell_opera, incompatibilita_e_divieti, committente, foro_controversie, ALTRO_IMPORTANTE"),
    S.IMPIANTI: ("importo_totale, canone_ed_extracanone, importo_a_ribasso, manodopera, oneri_sicurezza, durata, rinnovi_proroghe_opzioni, impianti_ed_edifici_consistenza, "
                 "attivita_e_frequenze, tempi_di_intervento_e_reperibilita, terzo_responsabile, abilitazioni_dm37_fgas_e_certificazioni, soa_categorie_classifiche, "
                 "fatturato_requisiti_economici, servizi_analoghi, personale_richiesto_e_clausola_sociale, ccnl_applicato, materiali_e_ricambi_a_carico_di, interventi_extra_come_si_pagano, "
                 "subappalto, avvalimento, criterio, criteri_offerta_tecnica_punteggi, formula_punteggio_prezzo, esclusione_anomale, sopralluogo, scadenza_offerte, scadenza_quesiti, "
                 "garanzie_polizze, pagamenti_anticipazione, revisione_prezzi, penali, anac_bollo, condizioni_partecipazione, come_candidarsi_e_operatori_invitati, contraente_uscente, "
                 "committente, foro_controversie, ALTRO_IMPORTANTE"),
}
CHIAVI = {     # dati che la verifica controlla sempre sul testo originale
    S.TECNICI: ["importo_totale", "corrispettivo_calcolo_parcella_per_ogni_prestazione_o_fase", "parte_fissa_e_parte_ribassabile", "prestazioni_richieste", "prestazioni_opzionali", "id_opere_classi_categorie_importi", "durata", "tempi_di_consegna_per_fase",
                "gruppo_di_lavoro_figure_professionali", "fatturato_o_copertura_assicurativa", "servizi_analoghi", "servizi_di_punta", "criterio", "criteri_offerta_tecnica_punteggi",
                "sopralluogo", "scadenza_offerte", "scadenza_quesiti", "garanzie_polizze", "committente", "foro_controversie", "subappalto"],
    S.IMPIANTI: ["importo_totale", "canone_ed_extracanone", "importo_a_ribasso", "manodopera", "oneri_sicurezza", "durata", "rinnovi_proroghe_opzioni", "impianti_ed_edifici_consistenza",
                 "tempi_di_intervento_e_reperibilita", "abilitazioni_dm37_fgas_e_certificazioni", "soa_categorie_classifiche", "fatturato_requisiti_economici", "servizi_analoghi", "criterio",
                 "criteri_offerta_tecnica_punteggi", "sopralluogo", "scadenza_offerte", "scadenza_quesiti", "garanzie_polizze", "committente", "foro_controversie", "subappalto"],
}
CHI = {S.TECNICI: ("studi di ingegneria e architettura e professionisti tecnici", "uno studio di ingegneria o architettura", "lo studio", "studi e professionisti tecnici"),
       S.IMPIANTI: ("imprese di impianti e manutenzioni", "un'impresa di impianti e manutenzioni", "l'impresa", "imprese di impianti e manutenzioni")}
ALTRO = {S.TECNICI: "clausole, obblighi e responsabilità del professionista, incompatibilità, tempi stretti, cause di esclusione, tutto ciò che serve a chi fa l'offerta",
         S.IMPIANTI: "clausole, obblighi e costi a carico dell'impresa (ricambi, reperibilità, personale da riassorbire, verifiche di legge), rischi, cause di esclusione, tutto ciò che serve a chi fa l'offerta"}

_FORMATO = {
    S.TECNICI: '''{"resoconto": {
   "titolo": "quale incarico e per quale opera, italiano normale, completo (es. 'Direzione lavori e sicurezza per il miglioramento sismico dell'istituto Marconi · Penne (PE)')",
   "lavori": "60-100 parole: cosa deve fare davvero lo studio, come lo spiegherebbe un ingegnere esperto a un collega: l'opera e il luogo, le prestazioni comprese,
              quelle opzionali, quanto vale l'opera, i tempi di consegna, le condizioni che pesano sul lavoro",
   "opere": [{"id": "ID opere come nei documenti (es. S.03)", "cosa": "max 8 parole", "importo": "importo dell'opera per quell'ID, come nei documenti"}]  (tutte quelle elencate; se i documenti non le indicano: lista vuota),
   "punteggi": [{"criterio": "max 10 parole", "punti": numero}]  (criteri principali dell'offerta tecnica più la voce "Prezzo" e, se c'è, "Tempo"; la somma deve fare il totale scritto nei documenti; senza offerta tecnica: lista vuota),
   "chi_puo": {"Geometra": {"esito": "solo|squadra|no", "perche": "max 25 parole, con il requisito scritto nei documenti che lo decide"}, "Ingegnere": {...}, "Architetto": {...}, "Geologo": {...}, "Perito industriale": {...}}
              (per OGNUNA di queste cinque professioni, un singolo professionista iscritto al suo albo: "solo" se le figure obbligatorie, gli albi richiesti e le prestazioni comprese possono essere
              coperti da lui; "squadra" se può partecipare solo in raggruppamento o portando altre figure obbligatorie; "no" se nessuna prestazione compresa rientra nella sua professione.
              Non valutare se ha il fatturato o i servizi svolti: se sono alti dillo in perche. Il geometra non può firmare strutture, opere idrauliche o in zona a rischio idrogeologico, né opere su beni vincolati; può invece fare il
              coordinatore della sicurezza (CSP/CSE), se ha i titoli dell'art. 98 del D.Lgs. 81/2008, rilievi, catasto e contabilità: se la gara comprende una di queste prestazioni il suo esito è "squadra", non "no"),
   "punti": [{"t": "Importo|Parcella|Prestazioni|Requisiti|Servizi svolti|Gruppo di lavoro|Offerta tecnica|Criterio|Sopralluogo|Garanzia|Durata|Chiarimenti|Offerta",
              "v": "valore breve e preciso", "fonte": "documento + paragrafo, breve"}]  (in quest'ordine, max 13; in Parcella: quanto vale ogni prestazione o fase nel calcolo dei corrispettivi
              (progetto, relazione geologica, sicurezza, direzione lavori, contabilità, collaudi, spese), solo con gli importi scritti nei documenti: se non ci sono, ometti la voce; in Importo scrivi la parte fissa e quella ribassabile se i documenti le indicano;
              in Servizi svolti: quali ID, quali importi e in quanti anni; in Gruppo di lavoro: le figure minime obbligatorie),
   "attenzione": ["max 3 frasi brevi: cose che fanno escludere o che sorprendono"]},''',
    S.IMPIANTI: '''{"resoconto": {
   "titolo": "quale servizio, su quali impianti e dove, italiano normale, completo (es. 'Manutenzione triennale degli ascensori delle scuole · Provincia di Pescara')",
   "lavori": "60-100 parole: cosa deve fare davvero l'impresa, come lo spiegherebbe il responsabile tecnico al caposquadra: impianti ed edifici, attività programmate e su chiamata,
              tempi di intervento e reperibilità, chi paga ricambi e materiali, durata",
   "impianti": [{"cosa": "tipo di impianto o edificio, max 8 parole", "quanti": "numero o quantità come nei documenti"}]  (max 8; se i documenti non danno quantità: lista vuota),
   "punteggi": [{"criterio": "max 10 parole", "punti": numero}]  (criteri principali dell'offerta tecnica più la voce "Prezzo"; la somma deve fare il totale scritto nei documenti; senza offerta tecnica: lista vuota),
   "punti": [{"t": "Importo|Durata|Requisiti|Abilitazioni|Reperibilità|Ricambi|Personale|Subappalto|Criterio|Sopralluogo|Garanzia|Chiarimenti|Offerta",
              "v": "valore breve e preciso", "fonte": "documento + paragrafo, breve"}]  (in quest'ordine, max 12; in Importo separa canone, extra canone, manodopera e sicurezza se i documenti li indicano),
   "attenzione": ["max 3 frasi brevi: cose che fanno escludere o che sorprendono"]},''',
}


def _cambia(t, *coppie):
    for a, b in coppie:
        if a not in t:
            raise SystemExit(f"istruzioni_settori: frase di partenza cambiata, da aggiornare: {a[:70]!r}")
        t = t.replace(a, b)
    return t


def istruzioni(settore, lettore, bozza, verifica, scheda, revisione, campi):
    """Le cinque istruzioni della catena per un settore."""
    molti, uno, lo, chi = CHI[settore]
    i, j = scheda.index('{"resoconto": {'), scheda.index(' "chiarire": [')
    scheda = scheda[:i] + _FORMATO[settore] + "\n" + scheda[j:]
    return {
        "1_lettura": _cambia(lettore, (campi, CAMPI[settore]), ("per imprese edili", "per " + molti),
                             ("clausole, obblighi, oneri a carico dell'impresa, vincoli di cantiere, rischi, tutto ciò che serve a chi fa l'offerta", ALTRO[settore])),
        "2_bozza": _cambia(bozza, (campi, CAMPI[settore])),
        "3_verifica": _cambia(verifica, ("vanno a imprese edili", "vanno a " + chi), ("cambia prezzo, rischio, requisiti, scadenze,\ngaranzie, durata, foro, committente, lavorazioni o quantità",
                                                                                   "cambia prezzo, rischio, requisiti, prestazioni, punteggi, scadenze,\ngaranzie, durata, foro, committente o quantità")),
        "4_scheda": _cambia(scheda, ("per un'impresa edile che deve decidere", "per " + uno + " che deve decidere"), ("e perché conta per l'impresa", "e perché conta per " + lo), ("Legge un'impresa:", "Legge " + uno + ":")),
        "5_revisione": _cambia(revisione, ("vanno a imprese edili", "vanno a " + chi),
                               ("importo e sue parti,\nmanodopera, categorie SOA e classifiche, requisiti, subappalto",
                                "importo e sue parti,\n" + ("parte fissa e ribassabile, prestazioni comprese e opzionali, ID opere con i loro importi, servizi svolti, gruppo di lavoro, requisiti, subappalto" if settore == S.TECNICI else
                                                            "canone ed extra canone, manodopera, impianti e quantità, abilitazioni, reperibilità, ricambi, requisiti, subappalto")),
                               ("stesse chiavi: titolo, lavori, lavorazioni, punti, attenzione", "stesse chiavi: titolo, lavori, " + ("opere" if settore == S.TECNICI else "impianti") + ", punteggi, " + ("chi_puo, " if settore == S.TECNICI else "") + "punti, attenzione"),
                               ("descrizione dei lavori, lavorazioni,", "descrizione dell'incarico, punteggi uno per uno (la somma deve tornare),")),
    }


_A = {}


def avviso(cig):
    """(giorno, avviso, lotto) dai dati ANAC del giorno in cui la gara è uscita."""
    if cig not in _A:
        _A[cig] = None
        for t in glob.glob(f"testi/*/*/*/{cig}"):
            g = t[6:16]
            try:
                for a in json.load(gzip.open(f"data/{g}.json.gz", "rt")):
                    for it in a.get("items") or []:
                        if it.get("cig") == cig and a.get("tipo") == "avviso":
                            _A[cig] = (g, a, it)
            except Exception:
                pass
    return _A[cig]


def settore(cig):
    """Settore di una gara di SERVIZI (None per i lavori: usano le istruzioni di sempre)."""
    x = avviso(cig)
    d = S.di(x[1], x[2]) if x and (x[2].get("natura") or "").lower() != "lavori" else None
    return d[0] if d else None
