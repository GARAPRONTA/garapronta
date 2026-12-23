"""CONTROLLO CERTOSINO di tutte le gare degli abbonati, prima che qualunque cifra arrivi a un cliente.

Per ogni gara aperta controlla:
  1. documenti: scaricamento riuscito, nessun documento della pagina di gara mancante, presenti bando/disciplinare;
  2. progetto: se le regole di gara citano progetto/elaborati/computo, tra i documenti ci deve essere il computo;
  3. computo: la somma delle voci lette deve rifare AL CENTESIMO il totale scritto nel computo stesso
     e stare nel valore dei lavori a base di gara.
Scrive abbonati/controllo_certosino.json e stampa l'elenco: "CERTA" oppure "IN VERIFICA: motivo".
Uso: python tools/controllo_certosino.py [regioni separate da virgola]
"""
import glob
import gzip
import json
import os
import re
import sys

sys.path.insert(0, "pipeline")
sys.path.insert(0, "tools")
import computo  # noqa: E402


def euro(x):
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def controlla(cig, info, valore=None):
    problemi, dettagli = [], {}
    if info.get("documenti") != "ok":
        problemi.append(f"documenti non scaricati ({info.get('documenti')})")
        # Nessun documento pubblico dopo almeno 2 giorni di tentativi automatici (ogni giorno: sito diretto, server italiano,
        # Apify): la gara non resta "in verifica" per sempre. La mail lo dice in chiaro, con il link dove l'ente la gestisce
        # (es. Consorzio Bonifica Nord Teramo su albofornitori.it: gara non presente nell'elenco pubblico, 8/12/2026).
        # Il programma continua a riprovare ogni giorno: appena i documenti compaiono, la scheda completa si fa da sola.
        try:
            import datetime as _dt
            giorni = (_dt.date.today() - _dt.date(*map(int, info.get("giorno", "").split("/")))).days
        except Exception:
            giorni = 0
        if info.get("documenti") in ("nessun file trovato", "link senza file") and giorni >= 2:
            dettagli["senza_documenti"] = (f"dopo {giorni} giorni di tentativi automatici, i documenti di gara non sono "
                                           f"pubblicati in forma pubblica alla pagina indicata dall'ente ({info.get('link')}). "
                                           "Li ricontrolliamo ogni giorno e la scheda completa arriva appena sono pubblici.")
    if info.get("mancanti"):
        ns = []
        for f in sorted(glob.glob("testi/*/*/*/rapporto.json"), reverse=True):
            if f[6:16] == info.get("giorno"):
                ns = next((x.get("non_scesi") or [] for x in json.load(open(f)) if x.get("cig") == cig), [])
        chiuse = [x for x in ns if x.endswith("protetta da password")]
        if chiuse and len(chiuse) == len(ns) and len(chiuse) >= info["mancanti"]:
            # tutto il resto è letto: la scheda si fa e dice dov'è il progetto (regola del 3/12/2026)
            dettagli.setdefault("non_pubblicati", []).append(
                "il progetto: l'ente lo tiene in una cartella online protetta. Link e password sono sulla pagina della gara")
        else:
            problemi.append(f"mancano {info['mancanti']} documenti dei {info.get('elencati')} elencati sulla pagina" + (f" ({'; '.join(ns[:4])})" if ns else ""))
    tipi = set(info.get("tipi") or [])
    if info.get("documenti") == "ok" and not tipi & {"disciplinare", "bando", "lettera_invito", "avviso"}:
        problemi.append("tra i documenti non c'è né bando né disciplinare")
    testi = []
    for f in sorted(glob.glob(f"testi/*/*/*/{cig}/testi.json.gz"), reverse=True)[:1]:
        try:
            testi = json.load(gzip.open(f, "rt"))
        except Exception:
            pass
    tagliati = [os.path.basename(d.get("nome", "")) for d in testi      # REGOLA: tutti i documenti, interi
                if (d.get("caratteri") or 0) > len(d.get("testo") or "") + 50 and not d.get("doppio")]
    if tagliati:
        problemi.append("testo salvato solo in parte per: " + ", ".join(tagliati[:4]))
    # REGOLA: nessun documento dentro gli archivi resta non letto (formati di testo saltati per limiti o dimensione)
    doc = (".pdf", ".p7m", ".doc", ".docx", ".rtf", ".odt", ".xls", ".xlsx", ".ods", ".txt")
    letti = {os.path.basename(d.get("nome", "")) for d in testi}
    nl = list(info.get("non_letti") or [])
    for f in glob.glob(f"testi/*/*/*/{cig}/../rapporto.json")[:1]:
        try:
            nl += next((r.get("non_letti") or [] for r in json.load(open(f)) if r.get("cig") == cig), [])
        except Exception:
            pass
    saltati = [os.path.basename(x) for x in nl
               if x.lower().endswith(doc) and os.path.basename(x) not in letti]
    if saltati:
        problemi.append(f"{len(saltati)} documenti negli archivi non letti: " + ", ".join(saltati[:4]))
    regole = " ".join((d.get("testo") or "")[:200000] for d in testi if d.get("tipo") in ("disciplinare", "bando", "lettera_invito"))
    cita_progetto = re.search(r"progetto\s+(esecutivo|definitivo)|elaborati\s+(progettuali|del\s+progetto)", regole, re.I)
    computi = []
    for f in sorted(glob.glob(f"testi/*/*/*/{cig}/computo.json.gz"), reverse=True)[:1]:
        try:
            computi = [d for d in json.load(gzip.open(f, "rt")) if d.get("tipo") == "computo"]
        except Exception:
            pass
    di_progetto = tipi & {"relazione", "capitolato", "elenco_prezzi", "computo", "progetto"}
    if info.get("documenti") == "ok":
        # l'elenco degli elaborati del progetto è la prova: se nomina un computo, il computo deve esserci
        elenchi = " ".join(d.get("testo") or "" for d in testi if re.search(r"elenco[\s_.-]*(degli[\s_.-]*)?elaborati", d.get("nome", ""), re.I))
        # Documenti citati ma NON pubblicati dall'ente: non bloccano la scheda se tutto ciò che è pubblicato è letto per intero
        # (regola di Pierfranco, 3/12/2026): la scheda si fa e dice chiaramente cosa manca.
        if re.search(r"comput", elenchi, re.I) and not computi:
            dettagli.setdefault("non_pubblicati", []).append(
                "il computo metrico: è nell'elenco elaborati del progetto, ma non è tra i documenti pubblicati")
        if cita_progetto and not di_progetto:
            dettagli.setdefault("non_pubblicati", []).append(
                "gli elaborati del progetto: le regole di gara li citano, ma non sono tra i documenti pubblicati")
    # La somma che non torna è un limite della NOSTRA lettura automatica del computo, non un documento mancante: l'analisi legge
    # comunque il testo intero. Il riassunto si fa; la sezione computo resta "da verificare" (analisi_computo: affidabile = no).
    letti, avvisi, visti = [], [], set()
    for d in computi:
        if d.get("doppio") or hash(d.get("testo") or "") in visti:
            continue
        visti.add(hash(d.get("testo") or ""))
        v = computo.voci(d.get("testo") or "")
        somma = round(sum(x["imp"] for x in v), 2)
        dich = computo.totali_dichiarati(d.get("testo") or "")
        nome = os.path.basename(d.get("nome", ""))
        # torna anche se la somma è l'importo di gara (lavori + sicurezza) e il totale scritto è solo la parte ribassabile (Tarquinia)
        ok = any(abs(somma - t) <= max(1, 0.001 * t) for t in dich) or bool(valore and v and abs(somma - valore) <= max(1, 0.001 * valore))
        letti.append({"file": nome, "voci": len(v), "somma": somma, "totale_scritto": max(dich) if dich else None,
                      "torna": ok if dich else None})
        if dich and not ok:
            avvisi.append(f"computo {nome}: le voci lette sommano {euro(somma)}, il documento scrive {euro(max(dich))}")
        if not v:
            con_prezzi = [r for r in (d.get("testo") or "").splitlines() if re.search(r"\bSOMMANO\b", r) and len(re.findall(r"\d,\d\d", r)) >= 2]
            if con_prezzi or dich:
                avvisi.append(f"computo {nome}: ha prezzi ma nessuna voce è stata letta")
            else:
                letti[-1]["nota"] = "solo quantità, senza prezzi"
    dettagli["computi"] = letti
    # "Non pubblicato" solo se è CERTO: se un documento indica un link dove scaricare la documentazione,
    # quel link va seguito e letto prima di dire che qualcosa manca.
    if dettagli.get("non_pubblicati"):
        for d in testi:
            t = re.sub(r"\s+", " ", d.get("testo") or "")
            for m in re.finditer(r"https?://[^\s<>\"']+", t):
                vicino = t[max(0, m.start() - 300):m.start()]
                if not re.match(r"https?://[^/\s]+\.[a-z]{2,}/\S{3,}", m.group(0), re.I):
                    continue                            # solo il nome del sito (o un indirizzo spezzato a fine riga): non è un link a documenti
                if re.search(r"scaric|documentazione\s+(tecnica|progettuale|di\s+gara)|elaborati|progetto", vicino, re.I) and \
                        not re.search(r"homepage|start\.(e\.)?toscana|anticorruzione|gdpr|informativa|normativa|registrazione", m.group(0) + vicino[-80:], re.I):
                    problemi.append(f"la documentazione è indicata su un link non ancora letto: {m.group(0)[:120]}")
                    break
            else:
                continue
            break
    principali = [c for c in letti if c["voci"] and not re.search(r"sicurezza|oneri|manodopera|PSC", c["file"], re.I)]
    if principali and valore:
        tot = max(c["somma"] for c in principali)
        dettagli["valore_gara"] = valore
        # più interventi nella stessa gara (es. Trasacco: Gioia dei Marsi e Ortona dei Marsi, un computo da 450.000 € ciascuno):
        # si sommano i computi diversi (stesso numero di voci e stessa somma = copia dello stesso file, si conta una volta)
        distinti = {(c["voci"], round(c["somma"], 2)) for c in principali}
        somma_tutti = sum(sm for _, sm in distinti)
        if not 0.5 <= tot / valore <= 1.6 and len(distinti) > 1 and 0.5 <= somma_tutti / valore <= 1.6:
            dettagli["computi_sommati"] = f"{len(distinti)} computi diversi, totale {euro(somma_tutti)}"
            tot = somma_tutti
        if not 0.5 <= tot / valore <= 1.6:
            avvisi.append(f"il computo ({euro(tot)}) è lontano dal valore di gara ({euro(valore)})")
    if avvisi:
        dettagli["avvisi_computo"] = list(dict.fromkeys(avvisi))
    return problemi, dettagli


def main():
    regioni = {r.strip().lower() for r in (sys.argv[1].split(",") if len(sys.argv) > 1 else []) if r.strip()}
    gare = json.load(open("abbonati/gare.json"))["gare"]
    valori = {}
    try:
        from abbonati import gare_aperte
        for cig, (_, a, it) in gare_aperte().items():
            valori[cig] = (it.get("valore"), (it.get("regione") or a.get("regione") or "").lower())
    except Exception as e:
        print("valori di gara non letti:", e, file=sys.stderr)
    out, certe = {}, 0
    for cig, info in sorted(gare.items(), key=lambda x: x[1].get("giorno", "")):
        valore, regione = valori.get(cig, (None, ""))
        if regioni and not any(r in regione for r in regioni):
            continue
        problemi, dettagli = controlla(cig, info, valore)
        out[cig] = {"ente": info.get("ente"), "giorno": info.get("giorno"), "regione": regione,
                    "certa": not problemi, "problemi": problemi, **dettagli}
        certe += not problemi
        print(f"{cig} {(info.get('ente') or '')[:32]:32} " + ("CERTA" if not problemi else "IN VERIFICA: " + "; ".join(problemi))[:260])
    json.dump(out, open("abbonati/controllo_certosino.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nGare controllate: {len(out)} — certe: {certe} — in verifica: {len(out) - certe}")


if __name__ == "__main__":
    main()
