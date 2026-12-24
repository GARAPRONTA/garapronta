"""REVISIONE DELLE SCHEDE SCRITTE DALLA CATENA, via API (dal 4/12/2026; sostituisce la revisione notturna con Opus,
che leggendo tutto con il piano Max ne esauriva i limiti).

Per ogni gara in revisione/da_rivedere.json con "rivista": false e non scaduta:
  1. Sonnet 5.5 (batch) riceve la scheda e legge PER INTERO i documenti che decidono la gara: pagina della gara sul
     portale (rettifiche e comunicazioni), bando, disciplinare, lettera d'invito/avviso, capitolato speciale (+ i controlli
     del programma e il riepilogo del computo). Il resto del progetto l'ha già letto per intero la catena (Haiku).
  2. Ricontrolla ogni dato della scheda (importi, manodopera, SOA e classifiche, scadenze, sopralluogo, garanzie, criterio,
     durata, foro, subappalto) e ogni punto da chiarire; restituisce la scheda corretta e l'elenco delle correzioni.
  3. Il PROGRAMMA verifica la scheda corretta: citazioni negli originali, importi e date presenti negli originali.
     Se la revisione introduce un dato che non si ritrova, quel dato resta da verificare (non si inventa nulla).
Uso: ANTHROPIC_API_KEY=... python3 tools/revisione_api.py [CIG ...]
"""
import datetime as dt, glob, gzip, json, os, re, sys
os.environ.setdefault("BASE_API", "analisi")
sys.path.insert(0, "tools")
sys.path.insert(0, "pipeline")
import controlli_codice as CC
from lettura_api import batch, costo, SINTESI
from catena import controlla_scheda, computo_riepilogo, motore, BASE
from coerenza import migliori

DECIDONO = re.compile(r"PAGINA DELLA GARA|bando|disciplinar|lettera.{0,10}invito|avviso|capitolato|\bcsa\b|rettific|chiariment|quesit|faq", re.I)
TETTO = 1_400_000      # caratteri per richiesta (~400.000 token): oltre, la gara va rivista in chat

SYS = """Sei il revisore finale di GaraPronta. Le schede vanno a imprese edili che decidono se fare l'offerta: devono essere
impeccabili. Ricevi una SCHEDA scritta da un'altra analisi e il TESTO INTERO dei documenti che decidono la gara (pagina della
gara sul portale con rettifiche e comunicazioni, bando, disciplinare, lettera d'invito, capitolato), più i controlli fatti
dal programma (importo che torna con ANAC, scadenza del portale, criterio: valgono sopra tutto) e il riepilogo del computo.
Leggi TUTTO il testo dei documenti, dall'inizio alla fine. Poi controlla OGNI affermazione della scheda: importo e sue parti,
manodopera, categorie SOA e classifiche, requisiti, subappalto, sopralluogo (obbligo, modalità, termine), garanzia provvisoria,
criterio e punteggi, scadenze di quesiti e offerte, durata, foro, descrizione dei lavori, lavorazioni, punti di attenzione,
punti da chiarire. Le rettifiche e comunicazioni della pagina del portale prevalgono su bando e disciplinare.
Ricevi anche gli APPUNTI della lettura completa di TUTTI gli altri documenti (computo, relazioni, tavole, PSC...), con citazioni
copiate parola per parola dagli originali, e l'elenco degli importi e delle date della scheda che il programma NON ha ritrovato
negli originali. Un dato della scheda che viene da documenti che non hai per intero (quantità del computo, materiali delle
relazioni) NON va tolto se è sostenuto dagli appunti o se non è nell'elenco dei numeri non ritrovati: è già stato letto e
verificato. Togli o correggi un dato solo se i documenti o gli appunti lo contraddicono, o se nessuna fonte lo sostiene.
Correggi ciò che è sbagliato o impreciso, togli ciò che nessuna fonte dice, aggiungi ciò che manca e cambia l'offerta
(cause di esclusione, discordanze vere tra documenti su importi, manodopera, garanzie, scadenze, requisiti).
Niente "circa" su date e importi; una data calcolata da una regola va scritta con la regola.
Rispondi SOLO con un JSON valido:
{"resoconto": {la scheda completa corretta, stesse chiavi: titolo, lavori, lavorazioni, punti, attenzione},
 "chiarire": [lista completa corretta, stesso formato, max 5; ogni citazione COPIATA ESATTA dal testo dei documenti],
 "correzioni": ["cosa hai cambiato e perché, una riga per correzione; lista vuota se la scheda era già esatta"],
 "dubbi": ["punti che i documenti forniti non bastano a verificare"]}"""


def docs_decisivi(cig, giorno):
    docs = []
    for f in glob.glob(f"testi/{giorno}/{cig}/testi.json.gz"):
        docs += [(d.get("nome", ""), d.get("tipo", ""), d.get("testo") or "") for d in json.load(gzip.open(f))]
    scelti = [(n, t) for n, tp, t in migliori(docs) if DECIDONO.search(n) or tp in ("bando", "disciplinare", "lettera_invito", "avviso", "capitolato")]
    scelti.sort(key=lambda x: (0 if "PAGINA DELLA GARA" in x[0] else 1 if re.search(r"bando|disciplinar|invito|avviso", x[0], re.I) else 2))
    testo, fuori = "", []
    for n, t in scelti:
        t = re.sub(r"[ \t]+", " ", t)
        if len(testo) + len(t) > TETTO:
            fuori.append(n); continue
        testo += f"\n\n##### DOCUMENTO: {n}\n{t}"
    return testo, [n for n, _ in scelti if n not in fuori], fuori


def appunti_altri(cig):
    """Appunti (con citazioni) della lettura completa: solo le righe dei documenti che il revisore non riceve per intero."""
    f = f"{BASE}/{cig}/appunti_compatti_v2.md"
    if not os.path.exists(f):
        return ""
    righe = [r for r in open(f).read().splitlines()
             if r.startswith("- ") and not re.search(r"DOC:\s*[^|]*(PAGINA DELLA GARA|bando|disciplinar|invito|avviso|capitolato|csa)", r, re.I)]
    return "\n".join(righe)[:300_000]


def main(argv):
    if motore() != "api":
        print("[revisione] motore: piano Claude, nessuna chiamata API", flush=True)
        return
    rev = json.load(open("revisione/da_rivedere.json"))
    oggi = str(dt.date.today())
    lista = []
    for c, v in rev.items():
        if argv and c not in argv:
            continue
        if v.get("rivista") and not argv:
            continue
        s = (CC.anac(c) or {}).get("s") or "9999-12-31"
        if s < oggi:
            continue
        lista.append((c, v["giorno"]))
    print(f"[revisione] gare da rivedere: {len(lista)}", flush=True)
    if not lista:
        return
    pacchi, info = [], {}
    for c, g in lista:
        reso = json.load(open(f"resoconti/{g}.json")).get(c) or {}
        c2 = (json.load(open(f"coerenza2/{g}.json")) if os.path.exists(f"coerenza2/{g}.json") else {}).get(c) or {}
        fin = json.load(open(f"{BASE}/{c}/finale.json")) if os.path.exists(f"{BASE}/{c}/finale.json") else {}
        testo, letti, fuori = docs_decisivi(c, g)
        info[c] = (g, letti, fuori)
        materiale = {"scheda": {"resoconto": {k: v for k, v in reso.items() if k != "fonte"}, "chiarire": c2.get("chiarire", [])},
                     "controlli_del_programma": fin.get("controlli"), "correzioni_del_programma": fin.get("correzioni"),
                     "riepilogo_computo": computo_riepilogo(c, g),
                     "numeri_non_ritrovati_dal_programma": rev[c].get("numeri_da_verificare") or [],
                     "appunti_lettura_completa_altri_documenti": appunti_altri(c)}
        pacchi.append({"custom_id": c, "params": {"model": SINTESI, "max_tokens": 48000, "system": SYS,
                       "output_config": {"effort": "medium"},
                       "messages": [{"role": "user", "content": json.dumps(materiale, ensure_ascii=False)
                                     + "\n\nTESTO INTERO DEI DOCUMENTI CHE DECIDONO LA GARA:" + testo}]}})
        print(f"[revisione] {c}: {len(letti)} documenti decisivi, {len(testo):,} caratteri" + (f" · NON entrati: {fuori}" if fuori else ""), flush=True)
    R = batch(pacchi, "revisione")
    spesa = 0.0
    for c, g in lista:
        t, u, stop = R.get(c, (None, {}, "assente"))
        spesa_c = costo(u, SINTESI)[2]
        spesa += spesa_c
        try:
            S = CC.js_testo(t)
            S["resoconto"] = S.get("resoconto") if isinstance(S.get("resoconto"), dict) else {}
            S["chiarire"] = [x for x in S.get("chiarire") or [] if isinstance(x, dict)]
            for x in S["chiarire"]:
                x["citazioni"] = [k for k in x.get("citazioni") or [] if isinstance(k, dict)]
            R0 = S["resoconto"]
            R0["punti"] = [x for x in R0.get("punti") or [] if isinstance(x, dict)]
            R0["lavorazioni"] = [x for x in R0.get("lavorazioni") or [] if isinstance(x, dict)]
        except Exception as e:
            print(f"[revisione] {c}: risposta non valida ({stop}) {e!r}", flush=True)
            continue
        reso = S.get("resoconto") or {}
        if not reso.get("titolo") or not reso.get("punti"):
            print(f"[revisione] {c}: scheda corretta incompleta, non scritta", flush=True)
            continue
        try:
            scartati, assenti = controlla_scheda(c, S)
        except Exception as e:
            print(f"[revisione] {c}: controllo della scheda non riuscito {e!r}", flush=True)
            continue
        reso["fonte"] = "catena"
        tutti = json.load(open(f"resoconti/{g}.json"))
        if (tutti.get(c) or {}).get("fonte", "catena") != "catena":
            continue
        tutti[c] = reso
        json.dump(tutti, open(f"resoconti/{g}.json", "w"), ensure_ascii=False, indent=1)
        c2 = json.load(open(f"coerenza2/{g}.json")) if os.path.exists(f"coerenza2/{g}.json") else {}
        c2[c] = {"ok": (c2.get(c) or {}).get("ok") or [], "chiarire": S.get("chiarire") or [], "fonte": "catena"}
        json.dump(c2, open(f"coerenza2/{g}.json", "w"), ensure_ascii=False, indent=1)
        _, letti, fuori = info[c]
        rev[c].update({"rivista": True, "rivista_il": str(dt.date.today()), "revisore": "Sonnet 5.5 via API (documenti decisivi per intero)",
                       "documenti_riletti": len(letti), "documenti_non_entrati": fuori,
                       "correzioni": S.get("correzioni") or [], "dubbi": S.get("dubbi") or [],
                       "citazioni_scartate_revisione": scartati, "numeri_da_verificare": assenti,
                       "costo_revisione_$": round(spesa_c, 3)})
        print(f"[revisione] {c}: {len(S.get('correzioni') or [])} correzioni · numeri non ritrovati {assenti} · {spesa_c:.3f} $", flush=True)
        for x in S.get("correzioni") or []:
            print(f"      - {str(x)[:220]}", flush=True)
        json.dump(rev, open("revisione/da_rivedere.json", "w"), ensure_ascii=False, indent=1)
    json.dump(rev, open("revisione/da_rivedere.json", "w"), ensure_ascii=False, indent=1)
    print(f"[revisione] SPESA: {spesa:.3f} $ per {len(lista)} gare", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
