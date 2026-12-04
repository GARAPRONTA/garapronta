"""PROVA (4/12/2026): scheda, verifica e revisione in UN SOLO passaggio Sonnet. Non tocca le schede: scrive in prove_api/unita/.

Parte da ciò che è già pagato per le gare in revisione: appunti della lettura completa (Haiku) e bozza dei dati (Haiku),
più i controlli del programma. Sonnet legge PER INTERO i documenti che decidono (pagina del portale, bando, disciplinare,
lettera d'invito, capitolato), riceve gli appunti con citazioni di tutti gli altri documenti, e scrive DIRETTAMENTE la scheda
finale con i punti da chiarire. Poi il programma la verifica come sempre. Confronto: le schede riviste del 4/12.
Uso: ANTHROPIC_API_KEY=... python3 tools/prova_unita.py [CIG ...]
"""
import json, os, re, sys
os.environ.setdefault("BASE_API", "analisi")
sys.path.insert(0, "tools")
sys.path.insert(0, "pipeline")
import controlli_codice as CC
from lettura_api import batch, costo, SINTESI
from catena import controlla_scheda, computo_riepilogo, SYS_SCHEDA, BASE
from revisione_api import docs_decisivi, appunti_altri

SYS = SYS_SCHEDA.split("Rispondi SOLO con un JSON valido:")[0] + """
QUESTA VOLTA NON ESISTE UNA SCHEDA DA CORREGGERE: la scrivi tu, e sei anche il revisore finale. Ricevi:
- il TESTO INTERO dei documenti che decidono la gara (pagina del portale con rettifiche e comunicazioni, bando, disciplinare,
  lettera d'invito, capitolato): leggilo TUTTO, dall'inizio alla fine;
- gli APPUNTI della lettura completa di tutti gli altri documenti (computo, relazioni, tavole, PSC...), con citazioni copiate
  parola per parola dagli originali, comprese le righe CONTRADDIZIONE;
- una BOZZA di dati estratta da un modello più semplice: è un aiuto, NON una fonte. Ogni dato va confermato sui documenti o
  sugli appunti; se la bozza sbaglia, vale il documento;
- i controlli del programma (importo che torna con ANAC, scadenza del portale, criterio): valgono sopra tutto;
- il riepilogo del computo per le lavorazioni.
Controlla in particolare: obbligo del sopralluogo (obbligatorio o facoltativo, modalità, termine), requisiti e patente a crediti,
importo e sue parti con la manodopera, garanzie, subappalto, criterio e punteggi (cosa è tabellare e cosa discrezionale),
scadenze di quesiti e offerte, durata, foro, cause di esclusione. Le rettifiche della pagina del portale prevalgono.
Le discordanze vere tra documenti (stesso dato con valori diversi) vanno nei punti da chiarire con almeno due citazioni COPIATE
ESATTE (dai documenti o dalle CIT degli appunti). Non sono discordanze: basi diverse (con o senza sicurezza o manodopera),
somme di parti, cose diverse. Niente "circa" su date e importi; niente frasi che dipendono dal giorno di lettura ("mancano N giorni").
Rispondi SOLO con un JSON valido: {"resoconto": {...}, "chiarire": [...], "ok": [], "dubbi": [...]} (formato come sopra)."""


def main(argv):
    rev = json.load(open("revisione/da_rivedere.json"))
    lista = [(c, v["giorno"]) for c, v in rev.items() if (not argv or c in argv) and v.get("revisore", "").startswith("Sonnet")]
    os.makedirs("prove_api/unita", exist_ok=True)
    pacchi = []
    for c, g in lista:
        testo, letti, fuori = docs_decisivi(c, g)
        fin = json.load(open(f"{BASE}/{c}/finale.json"))
        bozza = CC.js(f"{BASE}/{c}/bozza_v2.json")
        materiale = {"cig": c, "controlli_del_programma": fin.get("controlli"), "correzioni_del_programma": fin.get("correzioni"),
                     "bozza_dati": {k: v for k, v in bozza.items() if isinstance(v, dict) and "valore" in v},
                     "riepilogo_computo": computo_riepilogo(c, g),
                     "appunti_lettura_completa_altri_documenti": appunti_altri(c)}
        pacchi.append({"custom_id": c, "params": {"model": SINTESI, "max_tokens": 48000, "system": SYS,
                       "output_config": {"effort": "medium"},
                       "messages": [{"role": "user", "content": json.dumps(materiale, ensure_ascii=False)
                                     + "\n\nTESTO INTERO DEI DOCUMENTI CHE DECIDONO LA GARA:" + testo}]}})
    R = batch(pacchi, "unita")
    spesa = 0.0
    for c, g in lista:
        t, u, stop = R.get(c, (None, {}, "assente"))
        e = costo(u, SINTESI)[2]
        spesa += e
        try:
            S = CC.js_testo(t)
            S["resoconto"] = S.get("resoconto") if isinstance(S.get("resoconto"), dict) else {}
            S["chiarire"] = [x for x in S.get("chiarire") or [] if isinstance(x, dict)]
            for x in S["chiarire"]:
                x["citazioni"] = [k for k in x.get("citazioni") or [] if isinstance(k, dict)]
            S["resoconto"]["punti"] = [x for x in S["resoconto"].get("punti") or [] if isinstance(x, dict)]
            S["resoconto"]["lavorazioni"] = [x for x in S["resoconto"].get("lavorazioni") or [] if isinstance(x, dict)]
            scartati, assenti = controlla_scheda(c, S)
        except Exception as ex:
            print(f"[unita] {c}: non valida ({stop}) {ex!r}", flush=True)
            continue
        cv = json.load(open(f"{BASE}/{c}/costo_v2.json"))
        S["_costo"] = {"lettura": cv["lettura_$"], "bozza": round(cv["bozza"][2], 4), "unita": round(e, 4),
                       "totale": round(cv["lettura_$"] + cv["bozza"][2] + e, 4)}
        S["_controllo"] = {"citazioni_scartate": scartati, "numeri_non_ritrovati": assenti}
        json.dump(S, open(f"prove_api/unita/{c}.json", "w"), ensure_ascii=False, indent=1)
        print(f"[unita] {c}: totale gara {S['_costo']['totale']:.3f} $ (passaggio unico {e:.3f}) · citazioni scartate {len(scartati)} · numeri non ritrovati {assenti}", flush=True)
    print(f"[unita] SPESA DEL PASSAGGIO UNICO: {spesa:.3f} $ per {len(lista)} gare", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
