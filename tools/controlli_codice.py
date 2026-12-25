"""Controlli fatti dal PROGRAMMA (zero token) sulla scheda prodotta dalla catena API, prima che arrivi al cliente.

1. IMPORTO: dagli importi del bando/disciplinare cerca la somma che torna col valore ANAC (al centesimo o all'euro).
2. COMPUTI: totali di ogni computo; la loro somma va confrontata con i lavori.
3. DISCORDANZE: una "discordanza" tra due importi che si spiega con una somma (due computi da 450.000 = 900.000;
   base + sicurezza = totale) non è una discordanza: viene declassata con la spiegazione del calcolo.
4. DATE: scadenza confrontata con quella ANAC; date già passate, prima della pubblicazione, o di sabato/domenica.
5. CRITERIO: letto dai documenti di gara; se i documenti ne indicano uno solo, il "dubbio" del modello cade.
Uso: python3 tools/controlli_codice.py CIG [suffisso]   (legge prove_api/CIG/bozza_v2<suf>.json e verifica_v2<suf>.json)
"""
import os
import datetime as dt, glob, gzip, itertools, json, re, sys
BASE = __import__("os").environ.get("BASE_API", "prove_api")   # prove: prove_api/ · produzione: analisi/
sys.path.insert(0, "pipeline")
sys.path.insert(0, "tools")
from coerenza import NUMX, _n, euro, migliori, totale_computo

OGGI = dt.date.fromisoformat(os.environ["OGGI"]) if os.environ.get("OGGI") else dt.date.today()
MESI = {m: i + 1 for i, m in enumerate("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split())}
GIORNI = "lunedì martedì mercoledì giovedì venerdì sabato domenica".split()


def js_testo(t):
    """JSON dal testo di un modello; se è malformato (virgolette non chiuse, virgole mancanti) lo ripara."""
    m = re.search(r"\{.*\}", t or "", re.S)
    if not m:
        raise ValueError("nessun JSON nel testo")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        import json_repair     # pacchetto json-repair, installato nel workflow
        r = json_repair.loads(m.group(0))
        if not isinstance(r, dict) or not r:
            raise
        print("[json] testo del modello riparato", file=sys.stderr)
        return r


def js(f):
    return js_testo(open(f).read())


def anac(cig):
    for f in glob.glob("g/aperte/*.json"):
        s = open(f).read()
        if cig not in s:
            continue
        def giro(x):
            if isinstance(x, dict):
                if x.get("cig") == cig:
                    return x
                for v in x.values():
                    r = giro(v)
                    if r: return r
            elif isinstance(x, list):
                for v in x:
                    r = giro(v)
                    if r: return r
        r = giro(json.load(open(f)))
        if r:
            return r
    # le gare di servizi (impianti, servizi tecnici) non sono in g/aperte: importo e scadenza dall'avviso ANAC
    import istruzioni_settori as IS
    x = IS.avviso(cig)
    if x:
        s = x[2].get("scadenza") or x[1].get("scadenza") or ""
        return {"cig": cig, "v": x[2].get("valore"), "s": s[:10] or None}
    return {}


def documenti(cig):
    docs = []
    for f in glob.glob(f"testi/*/*/*/{cig}/*.json.gz"):
        docs += [(d.get("nome", ""), d.get("tipo", ""), d.get("testo") or "") for d in json.load(gzip.open(f))]
    return migliori(docs), glob.glob(f"testi/*/*/*/{cig}")[0].split("/")[1:4]


def importi_gara(docs):
    """Importi sulle righe 'importo / base d'asta / oneri / sicurezza / manodopera' di bando e disciplinare."""
    out = {}
    for nome, tipo, t in docs:
        if tipo not in ("bando", "disciplinare", "avviso", "lettera_invito") and not re.search(r"bando|disciplinar|avviso|invito", nome, re.I):
            continue
        for riga in re.split(r"(?<=\d,\d{2})\s+(?=\d\)|[A-Z])|\n", t):
            if re.search(r"base\s+d.asta|importo|oneri|sicurezza|manodopera", riga, re.I):
                for m in re.findall(NUMX, riga):
                    v = _n(m)
                    if v and v >= 1000:
                        out.setdefault(round(v, 2), re.sub(r"\s+", " ", riga.strip())[:160])
    return out


def somma_che_torna(valori, obiettivo, tol=1.0):
    vv = sorted(valori)
    for k in range(1, 5):
        for c in itertools.combinations(vv, k):
            if abs(sum(c) - obiettivo) <= tol:
                return c
    return None


def date_in(testo):
    out = []
    for g, m, a in re.findall(r"\b(\d{1,2})[/.](\d{1,2})[/.](20\d\d)\b", testo or ""):
        try: out.append(dt.date(int(a), int(m), int(g)))
        except ValueError: pass
    for g, m, a in re.findall(r"\b(\d{1,2})\s+(" + "|".join(MESI) + r")\s+(20\d\d)\b", (testo or "").lower()):
        try: out.append(dt.date(int(a), MESI[m], int(g)))
        except ValueError: pass
    return out


def main(cig, suf=""):
    B = js(f"{BASE}/{cig}/bozza_v2{suf}.json")
    V = js(f"{BASE}/{cig}/verifica_v2{suf}.json")
    P = json.load(open(f"{BASE}/{cig}/pacchetto_v2{suf}.json"))
    docs, (anno, mese, giorno) = documenti(cig)
    pubblicata = dt.date(int(anno), int(mese), int(giorno))
    A = anac(cig)
    controlli, correzioni = [], {}

    # 1. importo
    imp = importi_gara(docs)
    v_anac = A.get("v")
    combo = somma_che_torna(list(imp), v_anac) if v_anac else None
    if combo:
        controlli.append({"tipo": "importo", "esito": "ok",
                          "testo": f"Importo complessivo {euro(sum(combo))} = " + " + ".join(euro(x) for x in combo)
                                   + f" (bando/disciplinare); coincide con il valore ANAC ({euro(v_anac)})."})
        correzioni["importo_totale"] = euro(sum(combo)) + " = " + " + ".join(euro(x) for x in combo)
    elif v_anac:
        controlli.append({"tipo": "importo", "esito": "da verificare",
                          "testo": f"Nessuna somma degli importi del bando/disciplinare torna con il valore ANAC {euro(v_anac)}."})

    # 2. computi
    comp = [(n, totale_computo(t)) for n, tp, t in docs if tp == "computo" or re.search(r"computo", n, re.I)]
    comp = [(n, v) for n, v in comp if v]
    if comp:
        controlli.append({"tipo": "computi", "esito": "info",
                          "testo": "Totali dei computi: " + "; ".join(f"{n.split('/')[-1]} {euro(v)}" for n, v in comp)})

    # 3. discordanze tra importi spiegate da una somma
    noti = set(imp) | {v for _, v in comp}
    tot_docs = {}   # importi delle righe TOTALE/IMPORTO di tutti gli elaborati economici (quadri, stime, computi)
    for n, tp, t in docs:
        if tp in ("computo", "elenco_prezzi") or re.search(r"ECM|quadro|stima|computo|incidenza|costi della sicurezza", n, re.I):
            for riga in t.splitlines():
                if re.search(r"totale|importo|complessiv|oneri|sicurezza|manodopera|lotto", riga, re.I):
                    for m in re.findall(NUMX, riga):
                        v = _n(m)
                        if v and v >= 1000:
                            tot_docs.setdefault(round(v, 2), n.split("/")[-1][:60])
    for x in V.get("contraddizioni", []):
        if not str(x.get("esito", "")).startswith("vera"):
            continue
        orig = next((p for p in P.get("contraddizioni", []) if p.get("titolo") == x.get("titolo")), {})
        testo = " ".join(c.get("citazione") or "" for c in orig.get("citazioni") or [])   # solo le versioni citate
        nums = sorted({round(_n(m), 2) for m in re.findall(NUMX, testo) if _n(m) and _n(m) >= 1000})
        spiegazione = None
        for a, b in itertools.combinations(nums, 2):
            for k in range(2, 5):      # b = k computi da a
                if abs(b - k * a) <= 1 and sum(1 for _, v in comp if abs(v - a) <= 1) >= k:
                    spiegazione = f"{euro(b)} = {k} computi da {euro(a)} (uno per intervento): non è una discordanza."
            c = somma_che_torna(list(noti - {a, b}), b - a, tol=0.01)
            if c and not spiegazione:
                spiegazione = f"{euro(b)} = {euro(a)} + " + " + ".join(euro(y) for y in c) + ": basi diverse, non è una discordanza."
            if not spiegazione and round(b - a, 2) in tot_docs:   # b = a + un totale di un altro elaborato (es. l'altro intervento)
                spiegazione = (f"{euro(b)} = {euro(a)} + {euro(b - a)} ({tot_docs[round(b - a, 2)]}): "
                               "è la somma delle parti, non una discordanza.")
        if spiegazione:
            x["esito_codice"] = "spiegata_dal_calcolo"
            x["spiegazione_codice"] = spiegazione
            controlli.append({"tipo": "discordanza spiegata", "esito": "declassata", "testo": f"{x.get('titolo')}: {spiegazione}"})

    # 4. date — la scadenza che vale è quella che la pagina della gara scrive OGGI (rettifiche e proroghe comprese)
    sc = (B.get("scadenza_offerte") or {}).get("valore", "")
    d_sc = sorted(date_in(sc), reverse=True)[:1]     # la scadenza è la data più avanti citata (le altre sono rettifiche, aperture superate)
    # se tra le date citate c'è quella di ANAC, la scadenza è quella: la più avanti è la seduta di apertura (lotti RFI del 22/12)
    if A.get("s") and dt.date.fromisoformat(A["s"]) in date_in(sc):
        d_sc = [dt.date.fromisoformat(A["s"])]
    rap = {}
    for f in glob.glob(f"testi/{anno}/{mese}/{giorno}/rapporto.json"):
        rap = next((r for r in json.load(open(f)) if r.get("cig") == cig), {})
    if rap.get("scadenza_portale"):
        d_por = dt.date.fromisoformat(rap["scadenza_portale"][:10])
        if d_sc and d_sc[0] != d_por:
            controlli.append({"tipo": "scadenza", "esito": "CORRETTA", "testo": f"La scheda dice {d_sc[0]:%d/%m/%Y}, la pagina della gara oggi {d_por:%d/%m/%Y} ({rap['scadenza_portale'][11:16]}): vale quella del portale."})
            correzioni["scadenza_offerte"] = f"{d_por:%d/%m/%Y} ore {rap['scadenza_portale'][11:16]} (pagina della gara, rettifiche comprese)"
            d_sc = [d_por]
        elif d_sc:
            controlli.append({"tipo": "scadenza", "esito": "ok", "testo": f"Scadenza {d_sc[0]:%d/%m/%Y} uguale a quella scritta oggi sulla pagina della gara."})
    if A.get("s"):
        d_anac = dt.date.fromisoformat(A["s"])
        if d_sc and d_sc[0] != d_anac and rap.get("scadenza_portale"):
            controlli.append({"tipo": "scadenza", "esito": "info", "testo": f"Il dato ANAC ({d_anac:%d/%m/%Y}) non è aggiornato: la pagina della gara dice {d_sc[0]:%d/%m/%Y}."})
        elif d_sc and d_sc[0] != d_anac:
            controlli.append({"tipo": "scadenza", "esito": "DISCORDE", "testo": f"Scadenza nei documenti {d_sc[0]:%d/%m/%Y}, su ANAC {d_anac:%d/%m/%Y}: verificare rettifiche sul portale."})
        elif d_sc:
            controlli.append({"tipo": "scadenza", "esito": "ok", "testo": f"Scadenza {d_sc[0]:%d/%m/%Y} ({GIORNI[d_sc[0].weekday()]}) uguale a quella ANAC."})
    for campo, v in B.items():
        if not isinstance(v, dict):
            continue
        dd = date_in(v.get("valore", ""))
        if campo in ("scadenza_offerte", "scadenza_quesiti"):
            dd = sorted(dd, reverse=True)[:1]
        for d in dd:
            if campo in ("scadenza_offerte", "scadenza_quesiti") and d < OGGI:
                controlli.append({"tipo": "data", "esito": "IMPOSSIBILE", "testo": f"{campo}: {d:%d/%m/%Y} è già passata (refuso? pubblicata il {pubblicata:%d/%m/%Y})."})
            if campo == "scadenza_offerte" and "scadenza_offerte" in correzioni:
                continue
            if campo == "scadenza_offerte" and d.weekday() >= 5:
                controlli.append({"tipo": "data", "esito": "attenzione", "testo": f"{campo}: {d:%d/%m/%Y} cade di {GIORNI[d.weekday()]}."})

    # 5. criterio
    tg = " ".join(t for n, tp, t in docs if tp in ("bando", "disciplinare") or re.search(r"bando|disciplinar", n, re.I))
    oepv = len(re.findall(r"economicamente\s+pi[uù]\s+vantaggiosa", tg, re.I))
    prezzo = len(re.findall(r"criterio\s+del\s+(minor|prezzo\s+pi[uù]\s+basso)|minor\s+prezzo", tg, re.I))
    if oepv and not prezzo:
        correzioni["criterio"] = "Offerta economicamente più vantaggiosa (unico criterio nei documenti di gara)"
        controlli.append({"tipo": "criterio", "esito": "ok", "testo": f"Bando e disciplinare indicano solo l'offerta economicamente più vantaggiosa ({oepv} volte, minor prezzo 0)."})
    elif prezzo and not oepv:
        correzioni["criterio"] = "Minor prezzo (unico criterio nei documenti di gara)"
        controlli.append({"tipo": "criterio", "esito": "ok", "testo": f"Bando e disciplinare indicano solo il minor prezzo ({prezzo} volte)."})
    elif oepv and prezzo:
        controlli.append({"tipo": "criterio", "esito": "da verificare", "testo": f"Nei documenti compaiono sia OEPV ({oepv}) sia minor prezzo ({prezzo})."})
    dk = V.get("dati_chiave", {})
    for campo in correzioni:
        if campo in dk and dk[campo].get("esito") == "dubbio":
            dk[campo]["esito"] = "risolto_dal_codice"
            dk[campo]["valore_codice"] = correzioni[campo]

    out = {"cig": cig, "pubblicata": str(pubblicata), "anac": {"importo": v_anac, "scadenza": A.get("s")},
           "controlli": controlli, "correzioni": correzioni, "verifica": V}
    json.dump(out, open(f"{BASE}/{cig}/finale{suf or '_v2'}.json", "w"), ensure_ascii=False, indent=1)
    print(f"== {cig}")
    for c in controlli:
        print(f"  [{c['esito']}] {c['tipo']}: {c['testo']}")
    vere = [x for x in V.get("contraddizioni", []) if x.get("esito") == "vera_rilevante" and not x.get("esito_codice")]
    print(f"  discordanze rilevanti che restano: {len(vere)}")
    for x in vere:
        print("   -", x["titolo"][:110])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "")
