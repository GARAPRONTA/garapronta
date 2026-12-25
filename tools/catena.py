"""CATENA DI ANALISI DELLE GARE DEGLI ABBONATI (produzione, dal 3/12/2026). Scrive la scheda (resoconti/ e coerenza2/).

Per ogni gara di un abbonato con il controllo certosino "certa" e ancora senza resoconto:
  1. Haiku 5.5 (batch) legge PER INTERO tutto il testo salvato (documenti + pagina della gara con rettifiche), parte per parte;
  2. Haiku scrive la bozza dei dati con citazioni; il programma prende dagli originali il contesto di ogni citazione;
  3. Sonnet 5.5 (batch) verifica dati chiave e discordanze sui contesti originali (vera / minore / falsa);
  4. il PROGRAMMA controlla importo (somma = valore ANAC), computi, discordanze spiegate da una somma, date, scadenza del portale;
  5. Sonnet scrive la scheda (titolo, cosa si fa, lavorazioni, punti, attenzione, punti da chiarire) usando SOLO quel materiale;
  6. il PROGRAMMA verifica la scheda: ogni citazione deve stare negli originali (altrimenti il punto è scartato), ogni
     importo e data deve comparire negli originali o nei controlli (altrimenti va in revisione).
Le gare scritte dalla catena vanno in revisione/da_rivedere.json: nelle prime settimane l'attività notturna le ricontrolla
per intero sugli originali.
Uso:  ANTHROPIC_API_KEY=... python3 tools/catena.py [CIG ...]      (senza CIG: tutte quelle da fare, scadenza più vicina prima)
"""
import datetime as dt, glob, gzip, hashlib, json, os, re, subprocess, sys, traceback
os.environ.setdefault("BASE_API", "analisi")
os.environ["SOLO_LETTURA"] = "1"
os.environ.setdefault("EFFORT_VERIFICA", "medium")
sys.path.insert(0, "tools")
sys.path.insert(0, "pipeline")
import lettura_api, lettura_api2, controlli_codice as CC
from lettura_api import batch, costo, SINTESI
from coerenza import NUMX, _n

BASE = os.environ["BASE_API"]
MAX_GARE = int(os.environ.get("MAX_GARE", "60"))      # protezione contro una notte anomala, non un tetto di qualità

SYS_SCHEDA = """Sei il redattore di GaraPronta. Scrivi la scheda di una gara d'appalto per un'impresa edile che deve decidere
se partecipare. Ricevi SOLO materiale già verificato: dati con citazioni copiate dai documenti, discordanze giudicate sui
testi originali, controlli fatti dal programma (importo, scadenza, criterio: questi valgono sopra tutto), riepilogo del computo.
Non usare nient'altro. Non inventare nulla: un dato che non è nel materiale non si scrive ("Non indicato nei documenti").
Mai "circa" su date e importi: se una data si ricava da una regola (es. "10 giorni prima della scadenza") scrivi la regola e la data calcolata.
Rispondi SOLO con un JSON valido:
{"resoconto": {
   "titolo": "cosa e dove, italiano normale, completo (es. 'Rifacimento della copertura della scuola Rodari · Comune di Novara')",
   "lavori": "60-100 parole: il lavoro vero come lo spiegherebbe il direttore tecnico al capocantiere: problema e luogo preciso,
              fasi e tecniche con i materiali principali, quantità che contano, condizioni di cantiere che pesano sul prezzo, durata",
   "lavorazioni": [{"cosa": "max 6 parole", "quota": intero percentuale sull'importo lavori}]  (3-6, raggruppate per tipo,
              SOLO dal riepilogo del computo fornito e con le cifre di quel riepilogo; senza riepilogo: senza "quota" o campo omesso),
   "punti": [{"t": "Importo|Requisiti|Subappalto|Sopralluogo|Garanzia|Criterio|Punti facili|Chiarimenti|Offerta",
              "v": "valore breve e preciso", "fonte": "documento + paragrafo, breve"}]  (in quest'ordine, max 9),
   "attenzione": ["max 3 frasi brevi: cose che fanno escludere o che sorprendono"]},
 "chiarire": [{"titolo": "max 70 caratteri", "dettaglio": "2-3 frasi con i numeri e perché conta per l'impresa",
               "domanda": "domanda formale pronta da mandare alla stazione appaltante",
               "citazioni": [{"doc": "nome documento", "dove": "documento, §", "testo": "frase COPIATA ESATTA dal materiale"}]}],
 "ok": []}
Regole: "chiarire" = solo le discordanze giudicate "vera_rilevante" e i "da chiarire" da tenere, max 5, le più importanti
per i soldi e per l'esclusione. Le citazioni vanno copiate ESATTAMENTE dalle citazioni del materiale (il programma le cerca
negli originali e scarta quelle che non trova). Le rettifiche del portale prevalgono. Italiano semplice, frasi brevi,
importi in euro come nei documenti. Legge un'impresa: non nominare mai il programma o i suoi controlli e non scrivere
ragionamenti a metà, solo il fatto accertato. Oggi è il """ + f"{dt.date.today():%d/%m/%Y}."


def _parole(nome, t):
    """Parole, date e numeri di un documento, senza ordine né spazi: lo stesso PDF letto da due versioni di pdftotext dà lo stesso risultato."""
    if "PAGINA DELLA GARA" in nome:
        m = re.search(r"\(letta il (\d\d/\d\d/\d{4})\)", t)
        t = re.sub(r"\(letta il \d\d/\d\d/\d{4}\)", "", t)
        if m:       # orologio della pagina = data di lettura + ora (es. "24/12/2026 03 : 01"): cambia a ogni lettura
            t = re.sub(re.escape(m.group(1)) + r"[\s,\-]*(?:ore\s*)?\d{1,2}\s*:\s*\d{2}(?:\s*:\s*\d{2})?", "", t)
        t = re.sub(r"(?i)data e ora (ufficiale|corrente|attuale)\s*:?\s*\d{1,2}/\d{1,2}/\d{4}\s*\d{1,2}\s*:\s*\d{2}(\s*:\s*\d{2})?", "", t)
    return sorted(set(re.findall(r"\d[\d.,/:\-]*\d|\w+", t.lower())))


def firma(cig, giorno):
    """Impronta del CONTENUTO dei documenti della gara. Cambia se cambia una parola, una data o un importo; non se cambiano
    impaginazione, ordine dei file o orologio del portale (fino al 24/12/2026 bastava questo a far rileggere e ripagare la gara)."""
    righe = set()
    for f in glob.glob(f"testi/{giorno}/{cig}/*.json.gz"):
        for d in json.load(gzip.open(f)):
            nome = d.get("nome") or ""
            righe.add(os.path.basename(nome) + "|" + " ".join(_parole(nome, d.get("testo") or "")))
    return hashlib.sha256("\n".join(sorted(righe)).encode()).hexdigest()[:16]


def gia_letta(cig, giorno):
    """Vero se questi stessi documenti sono già stati analizzati (firma.txt: una riga per ogni versione già letta;
    alcuni portali alternano due versioni della stessa pagina)."""
    f = f"{BASE}/{cig}/firma.txt"
    return os.path.exists(f) and firma(cig, giorno) in open(f).read().split()


def segna_letta(cig, giorno):
    f = f"{BASE}/{cig}/firma.txt"
    viste = open(f).read().split() if os.path.exists(f) else []
    x = firma(cig, giorno)
    open(f, "w").write("\n".join([v for v in viste if v != x][-5:] + [x]) + "\n")


def da_fare():
    gare = json.load(open("abbonati/gare.json"))["gare"]
    cert = json.load(open("abbonati/controllo_certosino.json"))
    out = []
    for cig, x in gare.items():
        giorno = x["giorno"]
        if not (cert.get(cig) or {}).get("certa"):
            continue
        reso = {}
        try:
            reso = json.load(open(f"resoconti/{giorno}.json")).get(cig) or {}
        except Exception:
            pass
        if reso and reso.get("fonte") != "catena":
            continue                    # scheda già scritta (e verificata) leggendo tutto: non si tocca
        if reso and gia_letta(cig, giorno):
            continue                    # già analizzata e i documenti non sono cambiati
        s = (CC.anac(cig) or {}).get("s") or "9999-12-31"
        if s < str(dt.date.today()):
            continue                    # scaduta
        out.append((s, cig, giorno))
    out.sort()
    return [(c, g) for _, c, g in out[:MAX_GARE]]


def computo_riepilogo(cig, giorno):
    try:
        docs = json.load(gzip.open(f"testi/{giorno}/{cig}/computo.json.gz"))
    except Exception:
        return ""
    docs = [d for d in docs if d.get("tipo") == "computo" and not re.search(r"sicurezza|psc|oneri", d.get("nome", ""), re.I)]
    out = []
    for d in docs[:4]:
        t = d.get("testo") or ""
        i = max(t.lower().rfind("riepilogo"), t.lower().rfind("riassunto"), t.lower().rfind("sommano"))
        pezzo = t[i:i + 12000] if i > len(t) * 0.5 else t[-12000:]
        out.append(f"### {d.get('nome')}\n{re.sub(r'[ \t]+', ' ', pezzo)}")
    return "\n\n".join(out)[:40000]


def materiale(cig, giorno):
    fin = json.load(open(f"{BASE}/{cig}/finale.json"))
    V = fin["verifica"]
    P = json.load(open(f"{BASE}/{cig}/pacchetto_v2.json"))
    B = CC.js(f"{BASE}/{cig}/bozza_v2.json")
    gara = json.load(open("abbonati/gare.json"))["gare"].get(cig, {})
    if not gara:
        import istruzioni_settori as IS
        x = IS.avviso(cig)
        gara = {"ente": x[1].get("ente"), "titolo": x[2].get("descr") or x[1].get("titolo")} if x else {}
    return {"cig": cig, "ente": gara.get("ente"), "oggetto": gara.get("titolo"),
            "controlli_del_programma": fin["controlli"], "correzioni_del_programma": fin["correzioni"],
            "dati": {k: v for k, v in B.items() if isinstance(v, dict) and "valore" in v},
            "contesti_originali_dati_chiave": P.get("dati_chiave"),
            "esito_verifica_dati": V.get("dati_chiave"),
            "discordanze": [dict(x, citazioni=next((p.get("citazioni") for p in P.get("contraddizioni", []) if p.get("titolo") == x.get("titolo")), []))
                            for x in V.get("contraddizioni", []) if str(x.get("esito", "")).startswith("vera") and not x.get("esito_codice")],
            "discordanze_spiegate_dal_programma": [x for x in V.get("contraddizioni", []) if x.get("esito_codice")],
            "da_chiarire": [dict(x, citazioni=next((p.get("citazioni") for p in P.get("da_chiarire", []) if p.get("titolo") == x.get("titolo")), []))
                            for x in V.get("da_chiarire", []) if x.get("esito") == "tenere"],
            "segnalazioni": V.get("segnalazioni"),
            "riepilogo_computo": computo_riepilogo(cig, giorno)}


def controlla_scheda(cig, S):
    """Il programma verifica la scheda: citazioni negli originali, importi e date presenti negli originali o nei controlli."""
    orig = lettura_api2.originali(cig)
    fin = json.load(open(f"{BASE}/{cig}/finale.json"))
    extra = json.dumps(fin["controlli"], ensure_ascii=False) + json.dumps(fin["correzioni"], ensure_ascii=False)
    scartati, numeri_assenti = [], []
    tenuti = []
    for x in S.get("chiarire") or []:
        cits = [c for c in x.get("citazioni") or [] if lettura_api2.contesto(c.get("testo", ""), orig)]
        if len(cits) < len(x.get("citazioni") or []):
            scartati += [c.get("testo", "")[:80] for c in x["citazioni"] if c not in cits]
        if cits:
            tenuti.append(dict(x, citazioni=cits))
    S["chiarire"] = tenuti
    R = S.get("resoconto") or {}
    testo_scheda = json.dumps({k: R.get(k) for k in ("lavori", "punti", "attenzione", "opere", "impianti")}, ensure_ascii=False)
    # stessi numeri e date scritti in modo diverso: "19´744,45" = 19.744,45 · "18.01.2027" = 18/01/2027
    t_orig = orig[0] + " " + " ".join(re.sub(r"[´'’]", ".", x) for x in re.findall(r"\d{1,3}(?:[´'’]\d{3})+(?:,\d+)?", orig[0])) \
        + " " + " ".join("/".join(x) for x in re.findall(r"\b(\d{1,2})[.\-/]+(\d{1,2})[.\-/]+(20\d\d)\b", orig[0]))
    for m in set(re.findall(NUMX, testo_scheda)):
        if m not in t_orig and m not in extra and m.replace(".", "") not in t_orig:
            numeri_assenti.append(m)
    for d in set(re.findall(r"\b\d{1,2}/\d{1,2}/20\d\d\b", testo_scheda)):
        if d not in t_orig and d not in extra:
            numeri_assenti.append(d)
    # le lavorazioni non comprendono oneri e costi della sicurezza (regola delle schede)
    R["lavorazioni"] = [l for l in R.get("lavorazioni") or [] if not re.search(r"sicurezza|oneri", l.get("cosa", ""), re.I)]
    q = [l.get("quota") for l in R.get("lavorazioni") or [] if isinstance(l.get("quota"), (int, float))]
    if q and not 85 <= sum(q) <= 101:
        numeri_assenti.append(f"quote lavorazioni sommano a {sum(q)}")
    pt = [x.get("punti") for x in R.get("punteggi") or [] if isinstance(x, dict) and isinstance(x.get("punti"), (int, float))]
    if pt and abs(sum(pt) - 100) > 0.01:
        numeri_assenti.append(f"punteggi sommano a {sum(pt)} e non a 100")
    return scartati, numeri_assenti


STATO = "abbonati/catena_stato.json"


def stato(errore=""):
    """Esito dell'ultimo giro: se l'analisi si ferma (es. credito API finito) il titolare lo sa dall'avviso del mattino."""
    print("[catena] stato:", errore or "ok", flush=True)
    json.dump({"ora": f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%MZ}", "errore": errore[:600]}, open(STATO, "w"), ensure_ascii=False, indent=1)


def motore():
    """"piano" = le gare le legge l'attività programmata col piano Claude (tools/lettura_piano.py); "api" = questa catena, a consumo."""
    f = "pipeline/motore_analisi.txt"
    return open(f).read().strip() if os.path.exists(f) else "api"


def main(argv):
    if motore() != "api":
        print("[catena] motore: piano Claude, nessuna chiamata API", flush=True)
        return
    if argv:
        gare = json.load(open("abbonati/gare.json"))["gare"]
        lista = [(c, gare[c]["giorno"] if c in gare else glob.glob(f"testi/*/*/*/{c}")[0][6:16]) for c in argv]
    else:
        lista = da_fare()
    print(f"[catena] gare da analizzare: {len(lista)}", flush=True)
    # prova da un centesimo di centesimo: se la chiave o il credito API non vanno lo si sa subito, anche nei giorni senza gare nuove
    lettura_api.api("POST", "messages", {"model": lettura_api.LETTORE, "max_tokens": 1, "messages": [{"role": "user", "content": "ok"}]})
    if not lista:
        return
    cigs = [c for c, _ in lista]
    if os.environ.get("RIPRENDI") == "1":     # lettura completa già fatta: si riparte dagli appunti salvati, senza ripagarla
        cigs = [c for c in cigs if os.path.exists(f"{BASE}/{c}/appunti.md")]
    else:
        conti = lettura_api.main(cigs)    # lettura completa (Haiku)
        # REGOLA: si leggono sempre tutti i documenti per intero. Se una parte non è stata letta la scheda non si scrive: si riprova al prossimo giro
        monche = [c for c in cigs if conti[c]["parti_fallite"]]
        if monche:
            stato(f"lettura incompleta, da riprovare: {', '.join(monche)}")
            cigs = [c for c in cigs if c not in monche]
            for c in monche:
                if os.path.exists(f"{BASE}/{c}/scheda.json"):     # restano gli appunti della lettura completa precedente
                    subprocess.run(["git", "checkout", "-q", "--", f"{BASE}/{c}/appunti.md", f"{BASE}/{c}/costo_lettura.json"])
        if not cigs:
            sys.exit(1)
    lettura_api2.main(cigs)               # bozza (Haiku) + verifica sugli originali (Sonnet)
    for c in cigs:
        try:
            CC.main(c, "")            # controlli del programma -> finale_v2.json
            os.replace(f"{BASE}/{c}/finale_v2.json", f"{BASE}/{c}/finale.json")
        except Exception as e:
            print(f"[catena] {c}: controlli non riusciti {e!r}", flush=True)
    pronte = [(c, g) for c, g in lista if c in cigs and os.path.exists(f"{BASE}/{c}/finale.json")]
    if not pronte:
        print("[catena] nessuna gara pronta per la scheda", flush=True)
        return
    R = batch([{"custom_id": c, "params": {"model": SINTESI, "max_tokens": 32000, "system": SYS_SCHEDA,
                "output_config": {"effort": "medium"},
                "messages": [{"role": "user", "content": json.dumps(materiale(c, g), ensure_ascii=False)}]}}
               for c, g in pronte], "scheda")
    revisione = json.load(open("revisione/da_rivedere.json")) if os.path.exists("revisione/da_rivedere.json") else {}
    spesa = 0.0
    for c, g in pronte:
        t, u, stop = R.get(c, (None, {}, "assente"))
        try:
            S = CC.js_testo(t)
        except Exception as e:
            print(f"[catena] {c}: scheda non valida ({stop}) {e!r}", flush=True)
            continue
        scartati, assenti = controlla_scheda(c, S)
        reso = S.get("resoconto") or {}
        if not reso.get("titolo") or not reso.get("punti"):
            print(f"[catena] {c}: scheda incompleta, non scritta", flush=True)
            continue
        reso["fonte"] = "catena"
        f = f"resoconti/{g}.json"
        os.makedirs(os.path.dirname(f), exist_ok=True)
        tutti = json.load(open(f)) if os.path.exists(f) else {}
        if (tutti.get(c) or {}).get("fonte", "catena") != "catena":
            continue                  # nel frattempo l'ha scritta la lettura completa: vince quella
        tutti[c] = reso
        json.dump(tutti, open(f, "w"), ensure_ascii=False, indent=1)
        f2 = f"coerenza2/{g}.json"
        os.makedirs(os.path.dirname(f2), exist_ok=True)
        c2 = json.load(open(f2)) if os.path.exists(f2) else {}
        c2[c] = {"ok": S.get("ok") or [], "chiarire": S.get("chiarire") or [], "fonte": "catena"}
        json.dump(c2, open(f2, "w"), ensure_ascii=False, indent=1)
        segna_letta(c, g)
        json.dump(S, open(f"{BASE}/{c}/scheda.json", "w"), ensure_ascii=False, indent=1)
        cs = json.load(open(f"{BASE}/{c}/costo_v2.json"))
        tot = cs["totale_$"] + costo(u, SINTESI)[2]
        spesa += tot
        revisione[c] = {"giorno": g, "scritta": str(dt.datetime.now())[:16], "costo_$": round(tot, 3),
                        "citazioni_scartate": scartati, "numeri_da_verificare": assenti, "rivista": False}
        print(f"[catena] {c}: scheda scritta · {tot:.3f} $ · citazioni scartate {len(scartati)} · numeri da verificare {assenti}", flush=True)
    os.makedirs("revisione", exist_ok=True)
    json.dump(revisione, open("revisione/da_rivedere.json", "w"), ensure_ascii=False, indent=1)
    print(f"[catena] SPESA DEL GIRO: {spesa:.3f} $ per {len(pronte)} gare", flush=True)


if __name__ == "__main__":
    try:
        stato()
        main(sys.argv[1:])
    except Exception as e:
        traceback.print_exc()
        stato(f"{type(e).__name__}: {e}")
        sys.exit(1)
