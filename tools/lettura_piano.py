"""LETTURA DELLE GARE CON IL PIANO CLAUDE (dal 24/12/2026: niente API a consumo).

Stesso metodo della catena (lettura completa Haiku, bozza Haiku, verifica Sonnet, scheda Sonnet, revisione Sonnet), eseguito dagli agenti
di un'attività programmata. Questo programma prepara i file di ingresso, controlla quelli di uscita e pubblica; non chiama nessuna API.
Il motore si sceglie in pipeline/motore_analisi.txt: "piano" oppure "api" (allora lavora .github/workflows/catena.yml).

  python3 tools/lettura_piano.py da_fare            → gare da analizzare, scadenza più vicina prima (max MAX_PIANO a giro)
  python3 tools/lettura_piano.py prepara CIG        → parti/parte_NNN.txt e istruzioni/
  python3 tools/lettura_piano.py unisci CIG         → appunti_K.md → appunti.md; si ferma se manca anche una sola parte
  python3 tools/lettura_piano.py bozza_input|verifica_input|controlli|scheda_input|revisione_input CIG
  python3 tools/lettura_piano.py pubblica CIG       → controlla la scheda e la scrive in resoconti/ e coerenza2/
  python3 tools/lettura_piano.py fine [mattino]     → rigenera elenchi e schede; con "mattino" fa partire l'email
"""
import datetime as dt, glob, json, os, re, shutil, subprocess, sys
from zoneinfo import ZoneInfo
os.environ["BASE_MAX"] = "analisi"
sys.path.insert(0, "tools")
sys.path.insert(0, "pipeline")
import max_prova as M
import catena as CA, controlli_codice as CC

B = "analisi"
MAX_PIANO = int(os.environ.get("MAX_PIANO", "12"))       # il piano ha un limite d'uso: il resto passa al giro dopo


def giorno(c):
    g = json.load(open("abbonati/gare.json"))["gare"].get(c, {}).get("giorno")
    return g or glob.glob(f"testi/*/*/*/{c}")[0][6:16]        # gara d'esempio, fuori dagli elenchi degli abbonati


def da_fare():
    tutte = CA.da_fare()
    for c, g in tutte[:MAX_PIANO]:
        print(c, g, f"{len(M.L1.parti(c))} parti")
    print(f"TOTALE {len(tutte)}" + (f" · {len(tutte) - MAX_PIANO} rimandate al prossimo giro" if len(tutte) > MAX_PIANO else ""))


def prepara(c):
    for f in glob.glob(f"{B}/{c}/appunti_[0-9]*.md") + [f"{B}/{c}/{x}" for x in ("revisione.json", "scheda.json", "bozza_v2.json", "verifica_v2.json", "finale.json")]:
        if os.path.exists(f):
            os.remove(f)          # niente resti di un'analisi vecchia: ogni passaggio deve produrre il suo file
    shutil.rmtree(f"{B}/{c}/parti", ignore_errors=True)
    M.prepara(c)


def unisci(c):
    n = len(glob.glob(f"{B}/{c}/parti/parte_*.txt"))
    sez = {}
    for f in sorted(glob.glob(f"{B}/{c}/appunti_[0-9]*.md")):
        for m in re.finditer(r"(?ms)^## parte_(\d+)[^\n]*\n(.*?)(?=^## parte_\d+|\Z)", open(f).read()):
            if len(m[2].strip()) > len(sez.get(int(m[1]), "")):
                sez[int(m[1])] = m[2].strip()
    mancano = [i for i in range(1, n + 1) if not sez.get(i)]
    if mancano or not n:
        sys.exit(f"{c}: LETTURA INCOMPLETA, parti da rileggere: {mancano}")
    open(f"{B}/{c}/appunti.md", "w").write("\n\n".join(f"## parte_{i:03d}\n{sez[i]}" for i in range(1, n + 1)))
    print(f"{c}: {n} parti lette su {n}")


def pubblica(c):
    g = giorno(c)
    S = CC.js(f"{B}/{c}/revisione.json")
    R = S["resoconto"] = S.get("resoconto") if isinstance(S.get("resoconto"), dict) else {}
    S["chiarire"] = [dict(x, citazioni=[k for k in x.get("citazioni") or [] if isinstance(k, dict)]) for x in S.get("chiarire") or [] if isinstance(x, dict)]
    R["punti"] = [x for x in R.get("punti") or [] if isinstance(x, dict)]
    for k in ("opere", "impianti", "punteggi"):          # campi dei settori impianti e servizi tecnici
        if k in R:
            R[k] = [x for x in R.get(k) or [] if isinstance(x, dict)]
    if "chi_puo" in R:
        cp = R["chi_puo"] if isinstance(R["chi_puo"], dict) else {}
        R["chi_puo"] = {k: {"esito": v["esito"], "perche": v["perche"].strip().rstrip(".")} for k, v in cp.items()
                        if isinstance(v, dict) and v.get("esito") in ("solo", "squadra", "no") and isinstance(v.get("perche"), str) and v["perche"].strip()}
    R["lavorazioni"] = [x for x in R.get("lavorazioni") or [] if isinstance(x, dict)]
    if not R.get("titolo") or not R.get("lavori") or not R["punti"]:
        sys.exit(f"{c}: SCHEDA INCOMPLETA, non pubblicata")
    scartati, assenti = CA.controlla_scheda(c, S)
    if assenti and "--conferma" not in sys.argv:
        sys.exit(f"{c}: NON PUBBLICATA, dati non ritrovati negli originali: {assenti}. Correggili in revisione.json sui documenti "
                 "(o, se sono calcolati da una regola scritta nei documenti, ripeti con --conferma)")
    R["fonte"] = "catena"
    for cart, v in (("resoconti", R), ("coerenza2", {"ok": S.get("ok") or [], "chiarire": S["chiarire"], "fonte": "catena"})):
        f = f"{cart}/{g}.json"
        os.makedirs(os.path.dirname(f), exist_ok=True)
        t = json.load(open(f)) if os.path.exists(f) else {}
        if cart == "resoconti" and (t.get(c) or {}).get("fonte", "catena") != "catena":
            sys.exit(f"{c}: c'è già una scheda scritta a mano, non la tocco")
        t[c] = v
        json.dump(t, open(f, "w"), ensure_ascii=False, indent=1)
    CA.segna_letta(c, g)
    rev = json.load(open("revisione/da_rivedere.json"))
    adesso = dt.datetime.now(ZoneInfo("Europe/Rome"))
    rev[c] = {"giorno": g, "scritta": f"{adesso:%Y-%m-%d %H:%M}", "costo_$": 0, "motore": "piano", "citazioni_scartate": scartati,
              "numeri_da_verificare": assenti, "rivista": True, "rivista_il": f"{adesso:%Y-%m-%d}", "correzioni": S.get("correzioni") or [], "dubbi": S.get("dubbi") or []}
    json.dump(rev, open("revisione/da_rivedere.json", "w"), ensure_ascii=False, indent=1)
    for x in ("parti", "istruzioni"):
        shutil.rmtree(f"{B}/{c}/{x}", ignore_errors=True)
    for f in glob.glob(f"{B}/{c}/input_*") + glob.glob(f"{B}/{c}/appunti_[0-9]*.md"):
        os.remove(f)
    print(f"{c}: pubblicata · citazioni scartate {len(scartati)} · punti da chiarire {len(S['chiarire'])}")


def fine(quando=""):
    for a in (["tools/abbonati.py", "gare"], ["tools/controllo_certosino.py"], ["tools/abbonati.py", "schede"], ["tools/settori_aperte.py", "schede"]):
        subprocess.run([sys.executable] + a, stdout=subprocess.DEVNULL, check=True)
    CA.stato()
    if quando == "mattino":        # il push di questo file fa partire l'email (invio.yml), anche se non c'erano gare nuove
        ieri = dt.datetime.now(ZoneInfo("Europe/Rome")) - dt.timedelta(days=1)
        os.makedirs(f"resoconti/{ieri:%Y/%m}", exist_ok=True)
        open(f"resoconti/{ieri:%Y/%m/%d}.mattino", "w").write(f"{dt.datetime.now(ZoneInfo('Europe/Rome')):%Y-%m-%d %H:%M}\n")
    print("Schede rigenerate" + (" · email pronta a partire" if quando else ""))


if __name__ == "__main__":
    cmd, *a = [x for x in sys.argv[1:] if not x.startswith("--")]
    {"da_fare": da_fare, "prepara": prepara, "unisci": unisci, "bozza_input": M.bozza_input, "verifica_input": M.verifica_input, "controlli": M.controlli,
     "scheda_input": M.scheda_input, "revisione_input": M.revisione_input, "pubblica": pubblica, "fine": fine}[cmd](*a)
