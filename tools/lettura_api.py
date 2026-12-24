"""PROVA lettura via API (3/12/2026). Non tocca la pipeline né le schede: scrive solo in prove_api/<CIG>/.

Per ogni gara:
  1. il programma prende TUTTO il testo salvato e toglie solo ciò che è sicuro (riduci.py: frasi identiche in
     >=6 gare senza cifre né parole chiave, doppioni nella stessa gara, righe di soli numeri) e gli spazi ripetuti;
  2. Haiku 5.5 (batch) legge per intero ogni parte da ~60.000 caratteri e scrive gli appunti con citazioni
     copiate parola per parola;
  3. Sonnet 5.5 (batch) dagli appunti scrive l'estratto (campi + discordanze) in JSON;
  4. il programma cerca OGNI citazione negli originali: ciò che non si ritrova è marcato e non vale.
Costo calcolato dai token reali restituiti dall'API (prezzi batch di platform.claude.com, 3/12/2026).
Uso: ANTHROPIC_API_KEY=... python3 tools/lettura_api.py CIG [CIG ...]
"""
import json, os, re, sys, time, urllib.request
BASE = __import__("os").environ.get("BASE_API", "prove_api")   # prove: prove_api/ · produzione: analisi/
sys.path.insert(0, "tools")
from riduci import riduci

KEY = os.environ["ANTHROPIC_API_KEY"]
LETTORE, SINTESI = "claude-haiku-5-5", "claude-sonnet-5-5"
PREZZO = {LETTORE: (0.05, 0.25), SINTESI: (1.00, 5.00)}   # $ per milione di token, batch (Haiku: prompt <= 100k)
PARTE = 60_000
SUF = os.environ.get("SUFFISSO", "")
EFFORT = os.environ.get("EFFORT_LETTURA")   # None = default del modello

CAMPI = ("importo_totale, lavori_a_ribasso, manodopera, oneri_sicurezza, corpo_misura, durata, "
         "accordo_quadro_e_contratti_applicativi, soa_categorie_classifiche, subappalto, criterio, punteggi_formula_prezzo, "
         "esclusione_anomale, sopralluogo, scadenza_offerte, scadenza_quesiti, garanzie_polizze, pagamenti_anticipazione_sal, "
         "penali, anac_bollo, condizioni_partecipazione, come_candidarsi_e_imprese_invitate, descrizione_lavori, "
         "quantita_principali, autorizzazioni_permessi, vincoli_e_interferenze_di_cantiere, committente, foro_controversie, "
         "ALTRO_IMPORTANTE")

SYS_LETTORE = f"""Sei il lettore di GaraPronta: leggi documenti di gare d'appalto italiane per imprese edili.
Ricevi UNA parte di testo di una gara. Leggila PER INTERO, dalla prima all'ultima riga: niente va saltato.
Scrivi gli appunti: un dato specifico per riga, nel formato
- CAMPO | valore | DOC: <nome del documento dalla riga "##### DOCUMENTO: ..."> | CIT: "<frase copiata PAROLA PER PAROLA dal testo, max 30 parole>"
CAMPI: {CAMPI}.
ALTRO_IMPORTANTE = clausole, obblighi, oneri a carico dell'impresa, vincoli di cantiere, rischi, tutto ciò che serve a chi fa l'offerta.
Regole: la CIT deve essere copiata esattamente come nel testo (stesse parole, stessi numeri). Non inventare, non dedurre, non riassumere dentro CIT.
Se nella parte uno stesso dato compare con valori diversi, scrivi anche una riga
- CONTRADDIZIONE | descrizione | CIT1: "..." (DOC: ...) | CIT2: "..." (DOC: ...)
Il documento "PAGINA DELLA GARA SUL PORTALE" contiene comunicazioni e rettifiche pubblicate DOPO bando e disciplinare
(scadenze spostate, sopralluogo cambiato, chiarimenti): annota ogni rettifica con il campo RETTIFICA e la data di pubblicazione.
Se la parte non contiene dati specifici della gara scrivi solo: nessun dato specifico."""

SYS_SINTESI = f"""Sei l'analista di GaraPronta. Ricevi gli appunti completi di una gara d'appalto, scritti leggendo per intero
tutti i documenti, parte per parte. Ogni appunto ha una citazione (CIT) copiata parola per parola dai documenti.
Scrivi SOLO un oggetto JSON (niente testo fuori dal JSON) con queste chiavi:
- una chiave per ciascun campo: {CAMPI}. Valore: {{"valore": "...", "citazioni": [{{"doc": "...", "testo": "..."}}]}}.
  Se il dato non c'è negli appunti: {{"valore": "non indicato nei documenti", "citazioni": []}}.
- "contraddizioni": lista di {{"titolo": "...", "dettaglio": "perché conta per chi fa l'offerta", "citazioni": [almeno due, una per ciascuna versione]}}.
  Solo discordanze VERE sullo stesso dato: non lo sono valori riferiti a cose diverse (es. importo con e senza sicurezza,
  percentuali calcolate su basi diverse, quantità di lavorazioni diverse, malta e calcestruzzo).
- "da_chiarire": lista di punti poco chiari o mancanti che conviene chiedere alla stazione appaltante, con citazioni.
REGOLE ASSOLUTE: ogni "testo" di citazione deve essere copiato ESATTAMENTE da una CIT degli appunti, senza cambiare
una parola. Nessun dato senza citazione. Non inventare nulla. Se due appunti dicono cose diverse sullo stesso dato,
non scegliere: mettilo nelle contraddizioni.
SII CONCISO: "valore" al massimo 40 parole; al massimo 2 citazioni per campo (le più precise); citazioni brevi
(la parte che contiene il dato, max 25 parole). Il JSON deve essere completo e valido."""


def api(metodo, percorso, corpo=None):
    req = urllib.request.Request("https://api.anthropic.com/v1/" + percorso, method=metodo,
                                 data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"x-api-key": KEY, "anthropic-version": "2023-06-01",
                                          "content-type": "application/json"})
    for prova in range(5):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            testo = e.read().decode("utf-8", "ignore")[:400]
            if e.code not in (408, 409, 429, 500, 502, 503, 504, 529) or prova == 4:
                raise RuntimeError(f"API {e.code}: {testo}") from None     # il motivo vero (es. credito finito), non solo il numero
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if metodo != "GET" or prova == 4:       # un invio non si ripete alla cieca: si pagherebbe due volte
                raise
        time.sleep(20 * (prova + 1))


def batch(richieste, etichetta):
    """Invia un batch, aspetta la fine, restituisce {custom_id: (testo, usage)}."""
    b = json.loads(api("POST", "messages/batches", {"requests": richieste}))
    print(f"[{etichetta}] batch {b['id']}: {len(richieste)} richieste", flush=True)
    t0 = time.time()
    while b["processing_status"] != "ended":
        time.sleep(60)
        b = json.loads(api("GET", f"messages/batches/{b['id']}"))
        print(f"[{etichetta}] {int(time.time() - t0)}s {b['request_counts']}", flush=True)
    out = {}
    for riga in api("GET", f"messages/batches/{b['id']}/results").decode().splitlines():
        r = json.loads(riga)
        if r["result"]["type"] == "succeeded":
            m = r["result"]["message"]
            out[r["custom_id"]] = ("".join(c.get("text", "") for c in m["content"]), m["usage"], m.get("stop_reason"))
        else:
            print(f"[{etichetta}] {r['custom_id']}: {json.dumps(r['result'], ensure_ascii=False)[:300]}", flush=True)
            out[r["custom_id"]] = (None, {}, r["result"]["type"])
    return out


def parti(cig):
    testo, _ = riduci(cig)
    testo = re.sub(r"[ \t]+", " ", testo)
    pezzi, cur, doc = [], "", ""
    for blocco in testo.split("\n\n##### DOCUMENTO: ")[1:]:
        testa, _, corpo = blocco.partition("\n")
        doc = "##### DOCUMENTO: " + testa
        righe = corpo.split("\n")
        cur += "\n\n" + doc + "\n"
        for r in righe:
            if len(cur) + len(r) > PARTE and len(cur) > 2000:
                pezzi.append(cur)
                cur = "\n\n" + doc + " (continua)\n"
            cur += r + "\n"
    if cur.strip():
        pezzi.append(cur)
    return pezzi


def costo(usage, modello):
    pi, po = PREZZO[modello]
    i = usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
    o = usage.get("output_tokens", 0)   # comprende il ragionamento interno (pagato come uscita)
    return i, o, i / 1e6 * pi + o / 1e6 * po


def main(cigs):
    P = {c: parti(c) for c in cigs}
    for c in cigs:
        print(f"{c}: {len(P[c])} parti, {sum(map(len, P[c])):,} caratteri", flush=True)
    rich = [{"custom_id": f"{c}-{i:03d}", "params": {
        "model": LETTORE, "max_tokens": 32000, "system": SYS_LETTORE,
        **({"output_config": {"effort": EFFORT}} if EFFORT else {}),
        "messages": [{"role": "user", "content": f"Gara CIG {c}, parte {i + 1} di {len(P[c])}.\n\n{t}"}]}}
        for c in cigs for i, t in enumerate(P[c])]
    R = batch(rich, "lettura")
    rifare = [r for r in rich if R.get(r["custom_id"], (None, {}, ""))[0] is None or R[r["custom_id"]][2] == "max_tokens"]
    if rifare:
        for r in rifare:
            r["params"]["max_tokens"] = 64000
        R2 = batch(rifare, "lettura-ripetuta")
        for k, (t, u, stop) in R2.items():   # si pagano entrambi i tentativi
            u0 = R[k][1]
            somma = {x: (u0.get(x) or 0) + (u.get(x) or 0) for x in ("input_tokens", "output_tokens")}
            R[k] = (t, somma, stop)
    conti = {c: {"lettura": [0, 0, 0.0], "sintesi": [0, 0, 0.0], "parti": len(P[c]), "parti_fallite": 0} for c in cigs}
    appunti = {}
    for c in cigs:
        sez = []
        for i in range(len(P[c])):
            t, u, stop = R.get(f"{c}-{i:03d}", (None, {}, "assente"))
            if t is None or stop == "max_tokens":
                conti[c]["parti_fallite"] += 1
            conti[c]["ragionamento_lettura"] = conti[c].get("ragionamento_lettura", 0) + (u.get("output_tokens_details") or {}).get("thinking_tokens", 0)
            i_, o_, e_ = costo(u, LETTORE)
            conti[c]["lettura"] = [conti[c]["lettura"][0] + i_, conti[c]["lettura"][1] + o_, conti[c]["lettura"][2] + e_]
            sez.append(f"## parte_{i + 1:03d}" + (f" [ATTENZIONE: {stop}]" if stop != "end_turn" else "") + f"\n{t or ''}")
        appunti[c] = "\n\n".join(sez)
        os.makedirs(f"{BASE}/{c}", exist_ok=True)
        open(f"{BASE}/{c}/appunti{SUF}.md", "w").write(appunti[c])
        json.dump(conti[c], open(f"{BASE}/{c}/costo_lettura{SUF}.json", "w"), indent=1)
    if os.environ.get("SOLO_LETTURA"):
        return conti
    rich = [{"custom_id": c, "params": {
        "model": SINTESI, "max_tokens": 64000, "system": SYS_SINTESI,
        "messages": [{"role": "user", "content": f"Gara CIG {c}. Appunti completi ({len(P[c])} parti):\n\n{appunti[c]}"}]}}
        for c in cigs]
    S = batch(rich, "sintesi")
    for c in cigs:
        t, u, stop = S.get(c, (None, {}, "assente"))
        conti[c]["sintesi"] = list(costo(u, SINTESI))
        conti[c]["sintesi_stop"] = stop
        js = re.search(r"\{.*\}", t or "", re.S)
        open(f"{BASE}/{c}/estratto.json", "w").write(js.group(0) if js else (t or ""))
        conti[c]["totale_$"] = round(conti[c]["lettura"][2] + conti[c]["sintesi"][2], 4)
        json.dump(conti[c], open(f"{BASE}/{c}/costo.json", "w"), indent=1)
        print(c, json.dumps(conti[c]), flush=True)
    tot = sum(conti[c]["totale_$"] for c in cigs)
    print(f"COSTO TOTALE: {tot:.4f} $ per {len(cigs)} gare (media {tot / len(cigs):.4f} $)")


if __name__ == "__main__":
    main(sys.argv[1:])
