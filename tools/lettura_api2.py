"""PROVA 2 (3/12/2026): sintesi più economica, stessa lettura. Scrive solo in prove_api/<CIG>/ (file *_v2).

Parte dagli appunti completi già scritti da Haiku (prove_api/<CIG>/appunti.md, lettura per intero di ogni parte).
  1. il programma compatta gli appunti: via le righe "non presente / nessun dato" e i doppioni (stesso campo, stessa citazione);
  2. Haiku 5.5 (batch) scrive la bozza della scheda in JSON dagli appunti compatti;
  3. il programma cerca ogni citazione negli originali e ne prende il contesto (circa 600 caratteri attorno);
  4. Sonnet 5.5 (batch) riceve SOLO dati chiave + discordanze candidate + da chiarire, ciascuno col contesto preso
     dagli originali, e decide: vera e rilevante per chi fa l'offerta / irrilevante / falsa (con motivo).
Uso: ANTHROPIC_API_KEY=... python3 tools/lettura_api2.py CIG [CIG ...]
"""
import datetime as dt
import glob, gzip, json, os, re, sys
BASE = __import__("os").environ.get("BASE_API", "prove_api")   # prove: prove_api/ · produzione: analisi/
sys.path.insert(0, "tools")
from lettura_api import batch, costo, CAMPI, LETTORE, SINTESI, PREZZO

PREZZO[LETTORE + "+100k"] = (0.25, 1.25)
SUF = os.environ.get("SUFFISSO", "")
EB, EV = os.environ.get("EFFORT_BOZZA"), os.environ.get("EFFORT_VERIFICA")
eff = lambda e: {"output_config": {"effort": e}} if e else {}   # Haiku batch con prompt oltre 100.000 token

SYS_BOZZA = f"""Sei l'analista di GaraPronta. Ricevi gli appunti completi di una gara d'appalto, scritti leggendo per intero
tutti i documenti. Ogni appunto ha una citazione (CIT) copiata parola per parola dai documenti.
Scrivi SOLO un oggetto JSON valido con:
- una chiave per ciascun campo: {CAMPI}. Valore: {{"valore": "...", "citazioni": [{{"doc": "...", "testo": "..."}}]}}
  ("valore" max 40 parole; max 2 citazioni brevi per campo; se manca: {{"valore": "non indicato nei documenti", "citazioni": []}}).
- "contraddizioni": TUTTI i casi in cui lo stesso dato compare con valori diversi in punti diversi:
  lista di {{"titolo": "...", "dettaglio": "...", "citazioni": [almeno due, una per versione]}}. Nel dubbio includila:
  un controllo successivo la verificherà sugli originali.
- "da_chiarire": punti poco chiari o mancanti utili a chi fa l'offerta, con citazioni.
Le RETTIFICHE e le comunicazioni della "PAGINA DELLA GARA SUL PORTALE" sono successive e PREVALGONO su bando e disciplinare:
il valore del campo è quello rettificato, e nel valore va detto che è stato rettificato (con la data); il valore vecchio non è una contraddizione.
Ogni "testo" di citazione deve essere copiato ESATTAMENTE da una CIT degli appunti. Non inventare nulla."""

SYS_VERIFICA = """Sei il revisore finale di GaraPronta: le schede vanno a imprese edili che devono decidere se e come fare
l'offerta, e devono essere impeccabili. Ricevi i dati chiave e le discordanze candidate di una gara; per ogni
citazione hai il CONTESTO copiato dai documenti originali (oppure la nota che la citazione NON è stata ritrovata).
Giudica SOLO sui contesti originali. Le rettifiche e comunicazioni della "PAGINA DELLA GARA SUL PORTALE" prevalgono sui documenti
precedenti: un valore cambiato da una rettifica non è una contraddizione, ma il dato vale nella versione rettificata.
Rispondi SOLO con un JSON valido:
{"dati_chiave": {campo: {"esito": "confermato" | "dubbio", "nota": "..."}},
 "contraddizioni": [{"titolo": "...", "esito": "vera_rilevante" | "vera_minore" | "falsa", "motivo": "...",
                     "perche_conta": "...", "domanda_alla_stazione_appaltante": "..."}],
 "da_chiarire": [{"titolo": "...", "esito": "tenere" | "scartare", "motivo": "..."}],
 "segnalazioni": ["altro che dai contesti risulta errato o impossibile (es. date già passate, refusi su cifre)"]}
"falsa" = non è lo stesso dato (basi di calcolo diverse, cose diverse, importo con e senza sicurezza) o il contesto
non lo conferma. "vera_minore" = discordanza vera ma che non cambia nulla per l'offerta o il cantiere
(es. dettagli di PSC o di norme tecniche ripetute). "vera_rilevante" = cambia prezzo, rischio, requisiti, scadenze,
garanzie, durata, foro, committente, lavorazioni o quantità. Oggi è il """ + f"{dt.date.today():%d/%m/%Y}."


def compatta(appunti):
    viste, out = set(), []
    for r in appunti.splitlines():
        s = r.strip()
        if not s:
            continue
        if s.startswith("## parte_"):
            out.append(s); continue
        basso = s.lower()
        vuota = re.search(r"non presente|nessun dato|non indicat[oa] in questa parte|non specificat[oa] in questa parte|"
                          r"non (è )?riportat[oa] in questa parte", basso)
        if vuota and not re.search(r'cit: "[^"]{8,}', basso):
            continue
        m = re.match(r"-\s*([A-Za-z_]+)\s*\|.*?CIT:\s*\"(.+?)\"", s)
        chiave = (m.group(1).lower(), re.sub(r"\W+", " ", m.group(2).lower()).strip()) if m else basso
        if chiave in viste:
            continue
        viste.add(chiave)
        out.append(s)
    return "\n".join(out)


def originali(cig):
    t = ""
    for p in glob.glob(f"testi/*/*/*/{cig}/*.json.gz"):
        t += "\n".join(d.get("testo") or "" for d in json.load(gzip.open(p))) + "\n"
    t = re.sub(r"[‘’´`]", "'", re.sub(r"[“”«»]", '"', t))
    t = re.sub(r"\s+", " ", t)
    return t, t.lower()


def contesto(cit, orig):
    t, basso = orig
    c = re.sub(r"\s+", " ", re.sub(r"[‘’´`]", "'", re.sub(r"[“”«»]", '"', cit))).strip().lower()
    if len(c) < 8:
        return None
    i = basso.find(c)
    if i < 0:
        i = basso.find(c[:60]) if len(c) > 60 else -1
    if i < 0:
        return None
    return t[max(0, i - 300): i + len(c) + 300]


def pacchetto(cig, bozza, orig, chiave=None):
    chiave = chiave or ["importo_totale", "lavori_a_ribasso", "manodopera", "oneri_sicurezza", "corpo_misura", "durata",
              "soa_categorie_classifiche", "criterio", "sopralluogo", "scadenza_offerte", "scadenza_quesiti",
              "garanzie_polizze", "committente", "foro_controversie", "subappalto"]

    def cits(v):
        out = []
        for c in (v or {}).get("citazioni") or []:
            ctx = contesto(c.get("testo", ""), orig)
            out.append({"doc": c.get("doc"), "citazione": c.get("testo"),
                        "contesto_originale": ctx or "CITAZIONE NON RITROVATA NEGLI ORIGINALI"})
        return out
    return {
        "cig": cig,
        "dati_chiave": {k: {"valore": (bozza.get(k) or {}).get("valore"), "citazioni": cits(bozza.get(k))} for k in chiave},
        "contraddizioni": [{"titolo": x.get("titolo"), "dettaglio": x.get("dettaglio"), "citazioni": cits(x)}
                           for x in bozza.get("contraddizioni") or []],
        "da_chiarire": [{"titolo": x.get("titolo"), "dettaglio": x.get("dettaglio"), "citazioni": cits(x)}
                        for x in bozza.get("da_chiarire") or []],
    }


def js(t):
    from controlli_codice import js_testo
    try:
        return js_testo(t)
    except ValueError:
        return {}


def main(cigs):
    conti = {}
    comp = {}
    for c in cigs:
        a = open(f"{BASE}/{c}/appunti{SUF}.md").read()
        comp[c] = compatta(a)
        open(f"{BASE}/{c}/appunti_compatti_v2{SUF}.md", "w").write(comp[c])
        print(f"{c}: appunti {len(a):,} → compatti {len(comp[c]):,} caratteri", flush=True)
    B = batch([{"custom_id": c, "params": {"model": LETTORE, "max_tokens": 64000, "system": SYS_BOZZA, **eff(EB),
               "messages": [{"role": "user", "content": f"Gara CIG {c}. Appunti completi:\n\n{comp[c]}"}]}}
               for c in cigs], "bozza")
    pac = {}
    for c in cigs:
        t, u, stop = B[c]
        i, o, _ = costo(u, LETTORE)
        pi, po = PREZZO[LETTORE + "+100k"] if i > 100_000 else PREZZO[LETTORE]
        conti[c] = {"bozza": [i, o, i / 1e6 * pi + o / 1e6 * po], "bozza_stop": stop}
        open(f"{BASE}/{c}/bozza_v2{SUF}.json", "w").write(t or "")
        try:
            bozza = js(t)
        except Exception as e:
            print(c, "bozza non valida:", e); bozza = {}
        pac[c] = pacchetto(c, bozza, originali(c))
        json.dump(pac[c], open(f"{BASE}/{c}/pacchetto_v2{SUF}.json", "w"), ensure_ascii=False, indent=1)
    V = batch([{"custom_id": c, "params": {"model": SINTESI, "max_tokens": 48000, "system": SYS_VERIFICA, **eff(EV),
               "messages": [{"role": "user", "content": json.dumps(pac[c], ensure_ascii=False)}]}}
               for c in cigs], "verifica")
    tot = 0
    for c in cigs:
        t, u, stop = V[c]
        conti[c]["verifica"] = list(costo(u, SINTESI))
        conti[c]["verifica_stop"] = stop
        open(f"{BASE}/{c}/verifica_v2{SUF}.json", "w").write(t or "")
        conti[c]["totale_sintesi_$"] = round(conti[c]["bozza"][2] + conti[c]["verifica"][2], 4)
        vecchio = json.load(open(f"{BASE}/{c}/costo_lettura{SUF}.json" if os.path.exists(f"{BASE}/{c}/costo_lettura{SUF}.json") else f"{BASE}/{c}/costo.json"))
        conti[c]["lettura_$"] = round(vecchio["lettura"][2], 4)
        conti[c]["totale_$"] = round(conti[c]["lettura_$"] + conti[c]["totale_sintesi_$"], 4)
        tot += conti[c]["totale_$"]
        json.dump(conti[c], open(f"{BASE}/{c}/costo_v2{SUF}.json", "w"), indent=1)
        print(c, json.dumps(conti[c]), flush=True)
    print(f"COSTO TOTALE v2 (lettura + bozza + verifica): {tot:.4f} $ per {len(cigs)} gare (media {tot / len(cigs):.4f} $)")


if __name__ == "__main__":
    main(sys.argv[1:])
