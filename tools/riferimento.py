"""SET DI RIFERIMENTO (19/12/2026): le "risposte giuste" delle 8 gare Codimar, controllate dal programma sugli originali.

Per ogni gara prende la scheda finale (resoconti/) e il controllo computo/progetto (coerenza2/) e verifica, a costo zero:
  - ogni citazione deve comparire negli originali (testo salvato di TUTTI i documenti);
  - ogni importo, data, ora e percentuale scritto nei punti della scheda deve comparire negli originali.
Un fatto è "verificato" solo se tutto si ritrova; altrimenti va "da controllare a mano" (con il motivo).
Il set serve a misurare ogni metodo più economico: un metodo nuovo è accettato solo se ritrova gli stessi fatti
verificati e le stesse discordanze da chiarire, e se ogni citazione verificata arriva intatta al lettore.

Uso:  python3 tools/riferimento.py            (le 8 gare Codimar)   ·   python3 tools/riferimento.py CIG ...
Scrive riferimento/<CIG>.json e riferimento/RIEPILOGO.md
"""
import glob, gzip, json, os, re, sys, unicodedata

CODIMAR_8 = ["BDD1E45A50", "BDD6647689", "BDDD562671", "BDEB9D9F6E",
             "BDF5AB80BC", "BDF7772571", "BDFA9C5CD2", "BE0A810639"]
OUT = "riferimento"


def norm(t):
    t = unicodedata.normalize("NFKC", t or "").lower()
    t = t.replace("\u00ad", "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"[–—]", "-", t)
    t = re.sub(r"(?<=\d) ?\u0301(?=\d)", ".", t)     # separatore delle migliaia estratto come accento: 797´140 → 797.140
    t = re.sub(r"-\s*\n\s*", "", t)                     # parole spezzate a fine riga
    t = re.sub(r"\s+", " ", t).strip()
    return re.sub(r"(?<=\d): (?=\d\d\b)", ":", t)       # ore spezzate: 12: 00 → 12:00


def compatto(t):
    """Solo lettere e cifre: regge spazi e punteggiatura persi nell'estrazione dai PDF."""
    return re.sub(r"[^0-9a-zà-ÿ]", "", norm(t))


def originali(cig):
    docs = []
    for f in sorted(glob.glob(f"testi/*/*/*/{cig}/*.json.gz")):
        try:
            docs += json.load(gzip.open(f))
        except Exception:
            pass
    return docs


def trova_citazione(testo, docs):
    """(trovata, documento). Prima esatta normalizzata, poi compatta, poi per pezzi (citazione con '...')."""
    n, c = norm(testo), compatto(testo)
    if len(c) < 6:
        return None, None
    for d in docs:
        if n and n in d["_n"]:
            return "esatta", d.get("nome")
    for d in docs:
        if c in d["_c"]:
            return "esatta_senza_spazi", d.get("nome")
    pezzi = [compatto(p) for p in re.split(r"\.\.\.|…|\[\.\.\.\]", testo) if len(compatto(p)) >= 12]
    if len(pezzi) > 1:
        for d in docs:
            if all(p in d["_c"] for p in pezzi):
                return "a_pezzi", d.get("nome")
    return None, None


NUM = re.compile(r"\d{1,2}/\d{1,2}/\d{4}|\d{1,2}[:.]\d{2}(?=\s*(?:ore|h\b|$))|\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?\s*%|\d{4,}(?:,\d+)?")


def varianti(x):
    x = x.strip().rstrip("%").strip()
    v = {x}
    if "/" in x:                                         # data: 14/12/2026 → 14.12.2026, 14-12-2026, 14/12/26
        g, m, a = x.split("/")
        for gg in {g, g.zfill(2), str(int(g))}:
            for mm in {m, m.zfill(2), str(int(m))}:
                for s in "/.-":
                    v |= {f"{gg}{s}{mm}{s}{a}", f"{gg}{s}{mm}{s}{a[2:]}"}
    elif re.fullmatch(r"\d{1,2}[:.]\d{2}", x):           # ora
        h, mi = re.split(r"[:.]", x)
        v |= {f"{h}:{mi}", f"{h}.{mi}", f"{h.zfill(2)}:{mi}", f"{h.zfill(2)}.{mi}"}
    else:                                                # importo/numero: 161.470 → 161470, 161.470,00, 161,470.00
        intero, _, dec = x.partition(",")
        nudo = intero.replace(".", "")
        v |= {nudo, intero, f"{intero},00", f"{nudo},00"}
        if len(nudo) > 3:
            v.add(f"{int(nudo):,}".replace(",", " "))
            v.add(f"{int(nudo):,}")
        if dec:
            v |= {f"{nudo},{dec}", f"{nudo}.{dec}", f"{int(nudo):,}.{dec}"}
    return v


MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
        "ottobre", "novembre", "dicembre"]


IMP = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+|\d{4,})(?:,(\d{1,2}))?(?![\d])")


def importi(d):
    if "_imp" not in d:
        d["_imp"] = {int(a.replace(".", "")) + (int(b) / (10 ** len(b)) if b else 0) for a, b in IMP.findall(d["_n"])}
    return d["_imp"]


def trova_numero(x, docs):
    vs = varianti(x)
    importo = not re.search(r"[/:%]", x) and "," not in x
    dopo = r"(?:,\d{1,2})?(?![\d]|[.,]\d)" if importo else r"(?![\d]|[.,]\d)"   # 161.470 vale per 161.470,46
    pat = [r"(?<![\d.,])" + re.escape(s) + dopo for s in vs]
    if "/" in x:                                                     # 14/12/2026 vale anche per "14 dicembre 2026"
        g, m, a = x.split("/")
        mese = MESI[int(m) - 1]
        pat.append(rf"(?<!\d)0?{int(g)}\s*(?:°|º)?\s*(?:{mese}|{mese[:3]}\.?)\s+{a}")
    if importo and re.fullmatch(r"\d{1,3}(?:\.\d{3})+|\d{4,}", x.strip()):   # arrotondamento all'euro: 1.070.176 = 1.070.175,71
        v = int(x.strip().replace(".", ""))
        for d in docs:
            if any(abs(w - v) < 1 for w in importi(d)):
                return True
    for d in docs:
        if any(re.search(p, d["_n"]) for p in pat):
            return True
    return False


def calcolati(valore):
    """Numeri che la scheda ricava con un conto (es. somme, percentuali 'quota'): non si cercano letteralmente."""
    return bool(re.search(r"(?i)calcolat|somma|in tutto|totale ricavato", valore))


def una_gara(cig):
    giorno = None
    for f in sorted(glob.glob("resoconti/2026/*/*.json")):
        try:
            if cig in json.load(open(f)):
                giorno = f[len("resoconti/"):-5]
        except Exception:
            pass
    if not giorno:
        return {"cig": cig, "stato": "manca_scheda"}
    reso = json.load(open(f"resoconti/{giorno}.json"))[cig]
    try:
        coer = json.load(open(f"coerenza2/{giorno}.json")).get(cig) or {}
    except Exception:
        coer = {}
    docs = [d for d in originali(cig) if (d.get("testo") or "").strip()]
    for d in docs:
        d["_n"], d["_c"] = norm(d["testo"]), compatto(d["testo"])
    caratteri = sum(len(d["testo"]) for d in docs)

    fatti = []
    for p in reso.get("punti", []):
        nums = [] if calcolati(p.get("v", "")) else NUM.findall(p.get("v", ""))
        esiti = [{"n": x.strip(), "trovato": trova_numero(x, docs)} for x in dict.fromkeys(nums)]
        fatti.append({"campo": p.get("t"), "valore": p.get("v"), "fonte": p.get("fonte"), "numeri": esiti,
                      "stato": "verificato" if all(e["trovato"] for e in esiti) else "da_controllare"})

    citazioni, scoperte = [], []
    for tipo in ("chiarire", "ok"):
        for i, s in enumerate(coer.get(tipo, []) or []):
            cits = []
            for c in s.get("citazioni", []):
                modo, doc = trova_citazione(c.get("testo", ""), docs)
                cits.append({"doc_scheda": c.get("doc"), "testo": c.get("testo"), "trovata": modo, "nel_documento": doc})
            citazioni += cits
            scoperte.append({"tipo": tipo, "titolo": s.get("titolo") or s.get("testo"),
                             "citazioni_trovate": sum(1 for c in cits if c["trovata"]), "citazioni": len(cits),
                             "stato": "verificato" if cits and all(c["trovata"] for c in cits) else "da_controllare"})

    lav_num = [x for x in NUM.findall(reso.get("lavori", "")) if "%" not in x]
    lavori = [{"n": x, "trovato": trova_numero(x, docs)} for x in dict.fromkeys(lav_num)]

    da_contr = [f for f in fatti if f["stato"] != "verificato"] + [s for s in scoperte if s["stato"] != "verificato"]
    return {"cig": cig, "giorno": giorno, "titolo": reso.get("titolo"), "documenti_con_testo": len(docs),
            "caratteri_originali": caratteri, "fatti": fatti, "scoperte": scoperte, "citazioni": citazioni,
            "numeri_descrizione_lavori": lavori,
            "stato": "verificato" if not da_contr else "da_controllare_a_mano",
            "da_controllare": len(da_contr)}


def main(cigs):
    os.makedirs(OUT, exist_ok=True)
    righe = ["# Set di riferimento — 8 gare Codimar", "",
             "Controllato dal programma sugli originali (zero token). Fatto verificato = ogni cifra e ogni citazione "
             "si ritrova nei documenti.", "",
             "| CIG | caratteri | fatti verif. | scoperte verif. | citazioni trovate | cifre 'Cosa si fa' trovate | stato |",
             "|---|---:|---:|---:|---:|---:|---|"]
    for cig in cigs:
        r = una_gara(cig)
        json.dump(r, open(f"{OUT}/{cig}.json", "w"), ensure_ascii=False, indent=1)
        if r["stato"] == "manca_scheda":
            righe.append(f"| {cig} | – | – | – | – | – | manca la scheda |")
            continue
        fv = sum(f["stato"] == "verificato" for f in r["fatti"])
        sv = sum(s["stato"] == "verificato" for s in r["scoperte"])
        ct = sum(bool(c["trovata"]) for c in r["citazioni"])
        lt = sum(x["trovato"] for x in r["numeri_descrizione_lavori"])
        righe.append(f"| {cig} | {r['caratteri_originali']:,} | {fv}/{len(r['fatti'])} | {sv}/{len(r['scoperte'])} | "
                     f"{ct}/{len(r['citazioni'])} | {lt}/{len(r['numeri_descrizione_lavori'])} | {r['stato']} |")
    righe += ["", "## Da controllare a mano", ""]
    for cig in cigs:
        try:
            r = json.load(open(f"{OUT}/{cig}.json"))
        except Exception:
            continue
        for f in r.get("fatti", []):
            if f["stato"] != "verificato":
                mancano = [e["n"] for e in f["numeri"] if not e["trovato"]]
                righe.append(f"- {cig} · {f['campo']}: cifre non ritrovate {mancano} — «{f['valore']}»")
        for s in r.get("scoperte", []):
            if s["stato"] != "verificato":
                righe.append(f"- {cig} · {s['tipo']}: «{(s['titolo'] or '')[:90]}» — citazioni trovate "
                             f"{s['citazioni_trovate']}/{s['citazioni']}")
        for x in r.get("numeri_descrizione_lavori", []):
            if not x["trovato"]:
                righe.append(f"- {cig} · Cosa si fa: cifra {x['n']} non ritrovata (può essere arrotondata o calcolata)")
    open(f"{OUT}/RIEPILOGO.md", "w").write("\n".join(righe) + "\n")
    print("\n".join(righe))


if __name__ == "__main__":
    main(sys.argv[1:] or CODIMAR_8)
