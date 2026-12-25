"""PROVA SUL PIANO MAX (notte 4-5/12/2026): stesso metodo della catena API (lettura Haiku, bozza Haiku, verifica Sonnet,
scheda Sonnet, revisione Sonnet), ma eseguito da agenti Haiku/Sonnet dentro un'attività programmata di Claude.
Questo programma prepara i file di ingresso di ogni passaggio e raccoglie quelli di uscita; non chiama nessuna API.
Tutto in prove_max/<CIG>/ : non tocca schede, resoconti, coerenza2 o revisione.

  python3 tools/max_prova.py gare                 → CIG da provare (schede scritte dalla catena API nelle ultime 14 ore)
  python3 tools/max_prova.py prepara CIG          → parti/parte_NNN.txt + istruzioni/*.txt
  python3 tools/max_prova.py bozza_input CIG      → (dopo appunti.md) input_bozza.txt
  python3 tools/max_prova.py verifica_input CIG   → (dopo bozza_v2.json) input_verifica.json
  python3 tools/max_prova.py controlli CIG        → (dopo verifica_v2.json) finale.json
  python3 tools/max_prova.py scheda_input CIG     → input_scheda.json
  python3 tools/max_prova.py revisione_input CIG  → (dopo scheda.json) input_revisione.txt
  python3 tools/max_prova.py confronta CIG        → confronto.json con la scheda della catena API
"""
import datetime as dt, json, os, re, sys
os.environ["BASE_API"] = os.environ.get("BASE_MAX", "prove_max")
os.environ.setdefault("ANTHROPIC_API_KEY", "non-usata")
sys.path.insert(0, "tools")
sys.path.insert(0, "pipeline")
import lettura_api as L1, lettura_api2 as L2, controlli_codice as CC, catena as CA, revisione_api as RV, istruzioni_settori as IS

B = os.environ["BASE_API"]


def d(c):
    os.makedirs(f"{B}/{c}", exist_ok=True)
    return f"{B}/{c}"


def gare():
    rev = json.load(open("revisione/da_rivedere.json"))
    limite = (dt.datetime.now() - dt.timedelta(hours=14)).strftime("%Y-%m-%d %H:%M")
    nuove = [c for c, v in rev.items() if (v.get("scritta") or "") >= limite]
    print(" ".join(nuove) if nuove else "BE1AEFCE88 BE176A939C")


def prepara(c):
    p = d(c)
    os.makedirs(f"{p}/parti", exist_ok=True)
    os.makedirs(f"{p}/istruzioni", exist_ok=True)
    parti = L1.parti(c)
    for i, t in enumerate(parti):
        open(f"{p}/parti/parte_{i + 1:03d}.txt", "w").write(f"Gara CIG {c}, parte {i + 1} di {len(parti)}.\n\n{t}")
    I = {"1_lettura": L1.SYS_LETTORE, "2_bozza": L2.SYS_BOZZA, "3_verifica": L2.SYS_VERIFICA, "4_scheda": CA.SYS_SCHEDA, "5_revisione": RV.SYS}
    sett = IS.settore(c)
    if sett:          # impianti-manutenzioni e servizi tecnici: stesse regole, campi e scheda del loro settore
        I = IS.istruzioni(sett, *I.values(), L1.CAMPI)
        print(f"{c}: istruzioni per {sett}")
        _, a, it = IS.avviso(c)
        lotti = [x for x in a.get("items") or [] if x.get("cig")]
        if len(lotti) > 1:          # più lotti: la scheda è di uno solo, i valori degli altri non sono contraddizioni
            nota = (f"\n\nATTENZIONE, PIÙ LOTTI: la gara ha {len(lotti)} lotti. Il lavoro riguarda SOLO il lotto con CIG {c}: {(it.get('descr') or '')[:300]} "
                    f"(importo ANAC {it.get('valore') or 0:.2f} euro). Negli appunti scrivi sempre di quale lotto è ogni dato; nella bozza, nella scheda e nella revisione "
                    "usa solo i dati di questo lotto e quelli comuni a tutti. I valori diversi degli altri lotti NON sono contraddizioni.")
            I = {k: t + nota for k, t in I.items()}
    for k, t in I.items():
        open(f"{p}/istruzioni/{k}.txt", "w").write(t)
    print(f"{c}: {len(parti)} parti, {sum(map(len, parti)):,} caratteri")


def bozza_input(c):
    p = d(c)
    a = open(f"{p}/appunti.md").read()
    comp = L2.compatta(a)
    open(f"{p}/appunti_compatti_v2.md", "w").write(comp)
    open(f"{p}/input_bozza.txt", "w").write(f"Gara CIG {c}. Appunti completi:\n\n{comp}")
    print(f"{c}: appunti {len(a):,} → compatti {len(comp):,}")


def verifica_input(c):
    p = d(c)
    bozza = CC.js(f"{p}/bozza_v2.json")
    pac = L2.pacchetto(c, bozza, L2.originali(c), IS.CHIAVI.get(IS.settore(c)))
    json.dump(pac, open(f"{p}/pacchetto_v2.json", "w"), ensure_ascii=False, indent=1)
    json.dump(pac, open(f"{p}/input_verifica.json", "w"), ensure_ascii=False)
    print(f"{c}: pacchetto con {len(pac['contraddizioni'])} discordanze candidate")


def controlli(c):
    CC.main(c, "")
    os.replace(f"{B}/{c}/finale_v2.json", f"{B}/{c}/finale.json")


def scheda_input(c):
    g = CA.glob.glob(f"testi/*/*/*/{c}")[0][6:16]
    json.dump(CA.materiale(c, g), open(f"{d(c)}/input_scheda.json", "w"), ensure_ascii=False)
    print(f"{c}: materiale per la scheda pronto")


def revisione_input(c):
    g = CA.glob.glob(f"testi/*/*/*/{c}")[0][6:16]
    p = d(c)
    S = CC.js(f"{p}/scheda.json")
    fin = json.load(open(f"{p}/finale.json"))
    testo, letti, fuori = RV.docs_decisivi(c, g)
    rev = json.load(open("revisione/da_rivedere.json")).get(c, {})
    mat = {"scheda": {"resoconto": S.get("resoconto"), "chiarire": S.get("chiarire", [])},
           "controlli_del_programma": fin.get("controlli"), "correzioni_del_programma": fin.get("correzioni"),
           "riepilogo_computo": CA.computo_riepilogo(c, g),
           "numeri_non_ritrovati_dal_programma": rev.get("numeri_da_verificare") or [],
           "appunti_lettura_completa_altri_documenti": RV.appunti_altri(c)}
    open(f"{p}/input_revisione.txt", "w").write(json.dumps(mat, ensure_ascii=False)
                                                + "\n\nTESTO INTERO DEI DOCUMENTI CHE DECIDONO LA GARA:" + testo)
    print(f"{c}: revisione su {len(letti)} documenti decisivi ({len(testo):,} caratteri)")


def confronta(c):
    p = d(c)
    out = {"cig": c, "passaggi_completati": [f for f in ("appunti.md", "bozza_v2.json", "verifica_v2.json", "finale.json",
                                                          "scheda.json", "revisione.json") if os.path.exists(f"{p}/{f}")]}
    if os.path.exists(f"{p}/revisione.json"):
        M = CC.js(f"{p}/revisione.json")
        g = CA.glob.glob(f"testi/*/*/*/{c}")[0][6:16]
        A = json.load(open(f"resoconti/{g}.json")).get(c, {})
        A2 = (json.load(open(f"coerenza2/{g}.json")).get(c) or {}).get("chiarire", [])
        punti = lambda R: {x.get("t"): x.get("v") for x in (R or {}).get("punti", []) if isinstance(x, dict)}
        out["punti_max"], out["punti_api"] = punti(M.get("resoconto")), punti(A)
        out["chiarire_max"] = [x.get("titolo") for x in M.get("chiarire") or [] if isinstance(x, dict)]
        out["chiarire_api"] = [x.get("titolo") for x in A2]
        out["correzioni_revisione_max"] = M.get("correzioni")
        try:
            out["controllo_programma_max"] = dict(zip(("citazioni_scartate", "numeri_non_ritrovati"), CA.controlla_scheda(c, M)))
        except Exception as e:
            out["controllo_programma_max"] = repr(e)
    json.dump(out, open(f"{p}/confronto.json", "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in out if k in ("cig", "passaggi_completati")}, ensure_ascii=False))


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    {"gare": gare, "prepara": prepara, "bozza_input": bozza_input, "verifica_input": verifica_input, "controlli": controlli,
     "scheda_input": scheda_input, "revisione_input": revisione_input, "confronta": confronta}[cmd](*a)
