"""ULTIMO CONTROLLO PRIMA DELL'EMAIL (dal 23/12/2026). Zero token: lo fa il programma.

L'analisi dei documenti ha già i suoi controlli (verifica, controlli_codice, revisione). Qui si rilegge il PRODOTTO FINITO,
cioè la pagina g/CIG.html così come la vede l'impresa, e la si confronta con l'analisi e con ANAC. Nato perché il 23/12
l'analisi diceva giusto "ore 12:00" e "24 mesi" e la pagina scriveva "ore 01:00" e "30 giorni".

  python3 tools/controllo_finale.py            controlla le gare aperte, rigenera quelle con un errore, ricontrolla;
                                               se l'errore resta, il campo va "in verifica" (abbonati/controllo_finale.json)
  python3 tools/controllo_finale.py avviso     manda il riepilogo al titolare solo se c'è qualcosa in verifica (BREVO_API_KEY)
"""
import datetime as dt, glob, gzip, html, json, os, re, sys
sys.path.insert(0, "pipeline")
import garapronta as G
from zoneinfo import ZoneInfo

FILE = "abbonati/controllo_finale.json"
NOMI = {"scadenza": "Scadenza dell'offerta", "ora": "Ora della scadenza", "durata": "Durata dei lavori", "importo": "Importo",
        "soa": "Categorie SOA", "chiarire": "Punti da chiarire", "pagina": "Pagina", "date": "Date"}


def testo(s):
    s = re.sub(r"<(script|style)[\s\S]*?</\1>", "", s)
    s = re.sub(r"</?(?:p|div|li|tr|h\d|section|details|summary|br|td|th)\b[^>]*>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\xa0]+", " ", s))


data_ora = G.data_ora


def importi(t):
    return [float(x.replace(".", "").replace(",", ".")) for x in re.findall(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?)(?![\d.])", t)]


def durate(t):
    """Durate dei lavori dichiarate dall'analisi, in giorni."""
    out = []
    for m in re.finditer(r"(?<![\d.,])(\d\.\d{3}|\d{1,4})\s*(?:\([^)]{2,45}\)\s*)?(giorni|gg|mesi|anni)\b", t, re.I):
        prima = t[max(0, m.start() - 70):m.start()]
        if re.search(r"durata|lavori\s+in|esecuzione|ultimar|ultimazione|dura\b", prima, re.I) and \
           not re.search(r"offert|validit|garanzi|entro\s+$|prima|dalla|proroga|sospension|vincol|pagament", prima[-38:], re.I):
            out.append(int(m[1].replace(".", "")) * {"m": 30, "a": 365}.get(m[2][0].lower(), 1))
    return out


def controlla(cig, a, it, res, chiarire):
    """Restituisce [(campo, spiegazione)] confrontando la pagina pubblicata con l'analisi e con ANAC."""
    f = f"g/{cig}.html"
    grezzo = open(f, encoding="utf-8").read() if os.path.exists(f) else ""
    if len(grezzo) < 3000:
        return [("pagina", "la scheda manca o è vuota")]
    t, err = testo(grezzo), []
    ok = lambda campo: campo in G.campi_in_verifica(cig)          # già segnato: la pagina lo dice, non è più un errore
    punti = {p.get("t"): p.get("v") or "" for p in res.get("punti") or []}
    valore = it.get("valore") or 0
    indagine = "INDAGINI" in (a.get("tipologia") or "")

    if (G.VERIFICA_TXT in t or "Scadenza in verifica" in t or "ora in verifica" in t) and not G.campi_in_verifica(cig):
        err.append(("pagina", "la scheda ha ancora un 'in verifica' di un giro precedente"))

    # 1. scadenza e ora
    m = re.search(r"Scadenza (\d\d)/(\d\d)/(\d{4})(?: (\d\d):(\d\d))?", t)
    if m and not ok("scadenza"):
        d = dt.date(int(m[3]), int(m[2]), int(m[1]))
        ora = (int(m[4]), int(m[5])) if m[4] else None
        an_d, an_o = data_ora(punti.get("Offerta") or punti.get("Scadenza") or "")
        G.esito_documenti(it)
        portale = (G._RAPPORTI.get(cig) or {}).get("scadenza_portale")          # letta sulla pagina della gara: comprende le proroghe
        if an_d and an_d < d and portale and str(portale)[:10] == str(d):
            an_o = None
        elif an_d and an_d != d:
            err.append(("scadenza", f"la scheda dice {d:%d/%m/%Y}, i documenti letti dicono {an_d:%d/%m/%Y}"))
        elif ora and not ok("ora"):
            if ora[0] < 6:
                err.append(("ora", f"ora impossibile: {ora[0]:02d}:{ora[1]:02d}"))
            elif an_o and an_o != ora:
                err.append(("ora", f"la scheda dice {ora[0]:02d}:{ora[1]:02d}, i documenti letti dicono {an_o[0]:02d}:{an_o[1]:02d}"))
        c = re.search(r"(?:Ultimo giorno per i chiarimenti|Chiarimenti \([^)]*\)|Sopralluogo obbligatorio entro)\s+(\d\d)/(\d\d)/(\d{4})", t)
        if c and dt.date(int(c[3]), int(c[2]), int(c[1])) > d and not ok("date"):
            err.append(("date", "chiarimenti o sopralluogo risultano dopo la scadenza dell'offerta"))

    # 2. durata
    m = re.search(r"Durata (?:dei lavori|del contratto)\s+([\d.]+) (giorni|mesi)", t)
    if m and not ok("durata"):
        g = int(m[1].replace(".", "")) * (30 if m[2] == "mesi" else 1)
        dette = durate(" ".join([res.get("lavori") or ""] + list(punti.values())))
        if dette and not any(abs(g - x) <= max(5, .05 * x) for x in dette):
            err.append(("durata", f"la scheda dice {m[0].split(None, 3)[-1].strip()}, i documenti letti dicono {' / '.join(str(x) for x in sorted(set(dette)))} giorni"))
        elif not dette and (g < 10 or (valore > 500_000 and valore / g > (60_000 if g < 365 else 250_000))):
            err.append(("durata", f"{g} giorni per {valore:,.0f} € di lavori non è credibile".replace(",", ".")))

    # 3. importo: l'importo in grande deve ritrovarsi nell'analisi (complessivo, base di gara o con il quinto d'obbligo)
    nn = importi(punti.get("Importo") or "")
    if valore and nn and not ok("importo"):
        if not any(abs(n / valore - 1) < .02 for n in nn) and not any(.45 < n / valore < 1.35 for n in nn):
            err.append(("importo", f"ANAC dice {valore:,.0f} €, nei documenti letti il più vicino è {min(nn, key=lambda n: abs(n - valore)):,.0f} €".replace(",", ".")))

    if (it.get("natura") or "").lower() == "servizi":        # niente SOA né computo: restano i controlli su valori vuoti e sezioni
        if chiarire and "Da chiarire prima dell'offerta" not in t:
            err.append(("chiarire", f"{chiarire} punti da chiarire trovati ma non mostrati"))
        if re.search(r"\bNone\b|\bnan\b|\bNaN\b|undefined|\{[a-z_]+\}|/1970\b", t) or G._NOTA_INTERNA.search(t):
            err.append(("pagina", "c'è un valore vuoto o una nota interna nella pagina"))
        if res.get("lavori") and G.resoconto_certo(it)[0] and "Cosa chiedono" not in t:
            err.append(("pagina", "l'analisi c'è ma nella scheda manca 'Cosa chiedono'"))
        return err

    # 4. SOA: classifica della tabella contro quella scritta nei documenti (il quinto permette un gradino in meno)
    if not ok("soa"):
        scala, scritte = list(G.CLASSI), G.classi_analisi(it)
        for k, cl in re.findall(r"\n\s*(O[GS] ?\d{1,2}(?:-[AB])?)\b[^\n]*\n(?:[^\n]*\n){1,3}?\s*(VIII|VII|VI|IV-BIS|IV|V|III-BIS|III|II|I)\s*(?=\n)", t[t.find("Classifica minima"):][:2500]):
            q = (scritte.get(k.replace(" ", "")) or (None,))[0]
            if q in scala and scala.index(q) - scala.index(cl) not in (0, 1):
                err.append(("soa", f"{k}: la scheda dice classifica {cl}, i documenti letti dicono {q}"))

        righe_soa = t[t.find("Classifica minima"):][:2500]
        vuote = [k for k in scritte if (m2 := re.search(re.escape(re.sub(r"(O[GS])", r"\1 ", k)) + r" · \w+\s*\n[^\n]*\n\s*([^\n]*)", righe_soa)) and m2[1].strip() == "—"]
        if vuote:
            err.append(("soa", f"{', '.join(vuote)}: la classifica è nei documenti letti ma manca nella scheda"))
        for k, _, i in re.findall(r"(O[GS] ?\d{1,2}(?:-[AB])?) · (prevalente|scorporabile)\s*\n\s*([\d.]+) €", t[t.find("Classifica minima"):][:2500]):
            im = (scritte.get(k.replace(" ", "")) or (None, None))[1]
            if im and abs(float(i.replace(".", "")) / im - 1) > .01:
                err.append(("soa", f"{k}: la scheda dice {i} €, i documenti letti dicono {im:,.0f} €".replace(",", ".")))
        tab = re.findall(r"(O[GS] ?\d{1,2}(?:-[AB])?) · (prevalente|scorporabile)\s*\n\s*([\d.]+) €", t[t.find("Classifica minima"):][:2500])
        if len(tab) > 1:
            v = {k: float(i.replace(".", "")) for k, _, i in tab}
            pv = [k for k, r, _ in tab if r == "prevalente"]
            if pv and v[pv[0]] < .5 * max(v.values()):
                err.append(("soa", f"{pv[0]} è indicata come prevalente ma {max(v, key=v.get)} ha un importo molto più alto"))

    # 5. punti da chiarire trovati e non mostrati
    if chiarire and "Da chiarire prima dell'offerta" not in t:
        err.append(("chiarire", f"{chiarire} punti da chiarire trovati ma non mostrati"))

    # 6. pagina: valori vuoti, testi vietati, sezioni mancanti
    if re.search(r"\bNone\b|\bnan\b|\bNaN\b|undefined|\{[a-z_]+\}|/1970\b", t):
        err.append(("pagina", "c'è un valore vuoto nella pagina"))
    if G._NOTA_INTERNA.search(t):
        err.append(("pagina", "c'è una nota interna del programma"))
    ps = G.prevalente_scritta(it)
    tp = re.search(r"(O[GS] ?\d{1,2}(?:-[AB])?) · prevalente", t[t.find("Classifica minima"):][:2500])
    if ps and tp and tp[1].replace(" ", "") != ps and not ok("soa"):
        err.append(("soa", f"la scheda dice prevalente {tp[1]}, i documenti letti dicono {ps}"))
    if re.search(r"ribasso consigliat|ribasso (?:che|per) vince", t, re.I):
        err.append(("pagina", "c'è una dicitura sui ribassi che non usiamo più"))
    if res.get("lavori") and G.resoconto_certo(it)[0] and ("Cosa si fa" not in t or "In breve" not in t):
        err.append(("pagina", "l'analisi c'è ma nella scheda mancano 'Cosa si fa' o 'In breve'"))
    if not indagine and not m and "Scadenza Non indicata" in t and data_ora(punti.get("Offerta") or "")[0]:
        err.append(("scadenza", "la scheda non indica la scadenza, ma nei documenti c'è"))
    return err


def controlla_email(corpo):
    """Problemi nel testo dell'email finita (chiamata dall'invio, su ogni email)."""
    t, err = testo(corpo), []
    if re.search(r"\bNone\b|\bnan\b|\bNaN\b|undefined|\{[a-z_]+\}", t):
        err.append("valore vuoto nel testo")
    if re.search(r"\bore 0[0-5][:.]", t):
        err.append("ora notturna in una scadenza")
    if re.search(r"ribasso consigliat|ribasso (?:che|per) vince", t, re.I):
        err.append("dicitura sui ribassi che non usiamo più")
    if len(corpo.encode()) > 100_000:
        err.append(f"email troppo lunga ({len(corpo.encode()) // 1000} KB): Gmail taglia oltre i 102")
    for c in set(re.findall(r"/g/([A-Z0-9]{10})\.html", corpo)):
        if not os.path.exists(f"g/{c}.html"):
            err.append(f"link a una scheda che non esiste ({c})")
    return err


def gare_aperte():
    """(avviso, gara) di tutte le schede ancora aperte: l'avviso più recente per ogni CIG."""
    oggi, out = dt.datetime.now(ZoneInfo("Europe/Rome")).date(), {}
    for f in sorted(glob.glob("data/*/*/*.json.gz"))[-130:]:
        try:
            avvisi = json.load(gzip.open(f, "rt"))
        except Exception:
            continue
        for a in avvisi:
            if a.get("tipo") != "avviso" or a.get("tipologia") not in ("BANDI", "INDAGINI_DI_MERCATO_SOTTO_SOGLIA"):
                continue
            for it in a.get("items") or []:
                if it.get("cig") and os.path.exists(f"g/{it['cig']}.html"):
                    d, _ = G.giorni_a(G.scad_di(it, a) or "")
                    if d is None or d.date() >= oggi:
                        out[it["cig"]] = (a, it, f[5:15])
    return out


def main():
    res = {}
    for f in sorted(glob.glob("resoconti/*/*/*.json")):
        try:
            res.update(json.load(open(f)))
        except Exception as ex:
            print("resoconti non letti", f, ex)
    G.RESOCONTI = res
    aperte = gare_aperte()
    G.CAMPI_VERIFICA = {}                  # si riparte da zero ogni giorno: un dato corretto torna visibile da solo
    prima = (json.load(open(FILE)).get("gare") or {}) if os.path.exists(FILE) else {}

    def rigenera(cig):
        a, it, _ = aperte[cig]
        p = G.pagina_gara(a, it, "indagine" if a["tipologia"].startswith("INDAGINI") else "bando")
        open(f"g/{cig}.html", "w", encoding="utf-8").write(p)

    def giro(cigs):
        out = {}
        for c in cigs:
            a, it, _ = aperte[c]
            r = G.resoconto_certo(it)[0]
            try:
                n = len((G.coerenza_gara(it, G.analisi_computo(it)) or {}).get("chiarire") or []) if G._fase2(c) else 0
                e = controlla(c, a, it, r, n)
            except Exception as ex:
                e = [("pagina", f"controllo non riuscito: {ex!r}"[:150])]
            if e:
                out[c] = e
        return out

    for c in prima:                        # gare che ieri erano "in verifica": si rifanno pulite prima di controllarle
        if c in aperte:
            rigenera(c)
    primo = giro(aperte)
    print(f"Controllate {len(aperte)} schede aperte: {len(primo)} con qualcosa che non torna")
    for c in primo:
        rigenera(c)
    secondo = giro(primo)
    for c, e in secondo.items():
        G.CAMPI_VERIFICA[c] = sorted({x for x, _ in e})
    for c in secondo:
        rigenera(c)
    corrette = sorted(set(primo) - set(secondo))
    righe = {c: {"ente": aperte[c][0].get("ente"), "giorno": aperte[c][2], "in_verifica": G.CAMPI_VERIFICA[c],
                 "problemi": [f"{NOMI.get(k, k)}: {v}" for k, v in secondo[c]]} for c in secondo}
    json.dump({"aggiornato": dt.datetime.now(ZoneInfo("Europe/Rome")).strftime("%Y-%m-%d %H:%M"), "controllate": len(aperte),
               "corrette_da_sole": corrette, "gare": righe}, open(FILE, "w"), ensure_ascii=False, indent=1)
    print(f"Sistemate rigenerandole: {len(corrette)} · in verifica: {len(righe)}")
    for c, r in righe.items():
        print(" ", c, r["ente"], "|", "; ".join(r["problemi"]))


def avviso():
    d = json.load(open(FILE)) if os.path.exists(FILE) else {"gare": {}}
    mail = json.load(open("abbonati/controllo_email.json")) if os.path.exists("abbonati/controllo_email.json") else {}
    oggi = dt.datetime.now(ZoneInfo("Europe/Rome")).strftime("%Y-%m-%d")
    mie = json.load(open("abbonati/gare.json")).get("gare") or {} if os.path.exists("abbonati/gare.json") else {}
    fermo = not str(d.get("aggiornato") or "").startswith(oggi)
    gare = {c: r for c, r in (d.get("gare") or {}).items() if c in mie}           # si avvisa per le gare che arrivano a un abbonato
    brutte = mail.get("problemi") if mail.get("giorno") == oggi else None
    cat = (json.load(open("abbonati/catena_stato.json")) if os.path.exists("abbonati/catena_stato.json") else {}).get("errore")
    if not gare and not brutte and not fermo and not cat:
        print("Tutto torna: nessun avviso")
        return
    e = html.escape
    corpo = "<div style='font:15px/1.5 -apple-system,Arial,sans-serif;color:#1d1d1f;max-width:620px'><h2>Controllo prima dell'email</h2>"
    if fermo:
        corpo += "<p><b>Il controllo finale di oggi non è andato a termine.</b> L'email è partita con le schede dell'ultimo giro.</p>"
    if gare:
        corpo += "<p>In queste gare un dato non torna. Nella scheda e nell'email compare «in verifica» al suo posto.</p>" + "".join(
            f"<p><b>{e(r['ente'] or '')}</b> · <a href='{G.SITE}g/{c}.html'>{c}</a><br>" + "<br>".join(e(x) for x in r["problemi"]) + "</p>" for c, r in gare.items())
    if cat:
        corpo += f"<p><b>L'ultima analisi delle gare si è fermata:</b> {e(cat)}</p>"
    if brutte:
        corpo += "<p><b>Nell'email:</b><br>" + "<br>".join(e(x) for x in brutte) + "</p>"
    key = os.environ.get("BREVO_API_KEY")
    if not key:
        print("Avviso pronto ma manca BREVO_API_KEY\n", testo(corpo))
        return
    G.invia(key, os.environ.get("AVVISI_A") or "garapronta@gmail.com", f"GaraPronta · {len(gare)} gare con un dato in verifica" if gare else "GaraPronta · controllo prima dell'email", corpo + "</div>")
    print("Avviso inviato")


if __name__ == "__main__":
    avviso() if "avviso" in sys.argv[1:] else main()
