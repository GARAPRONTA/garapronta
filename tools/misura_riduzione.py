"""MISURA SUL SET DI RIFERIMENTO (19/12/2026): quanto testo arriva al lettore AI e se i fatti verificati sopravvivono.

Strati (tutti codice, zero token) misurati uno sopra l'altro:
  A. testo intero (oggi: la catena passa tutto a Haiku);
  B. riduci.py: doppioni nella gara + frasi standard (identiche in >= 6 gare dell'archivio, senza cifre né parole chiave)
     + righe di soli numeri fuori da computo ed elenco prezzi.
Regola di accettazione: TUTTE le citazioni verificate e TUTTE le cifre verificate del set di riferimento devono
comparire ancora nel testo ridotto. Se ne sparisce anche una, lo strato non va adottato così com'è.
Il costo in token è stimato con il rapporto caratteri/token misurato sulle letture vere già fatte (prove_api/*/costo*.json).

Uso: python3 tools/misura_riduzione.py   → riferimento/MISURA_RIDUZIONE.md
"""
import glob, gzip, json, sys
sys.path.insert(0, "tools")
import riferimento as R
from riduci import riduci, frasi, CHIAVE
import re
sys.argv += ["0.85"]
import prova_quasi_standard as Q
sys.argv.pop()


def strati(cig, comuni, quota=0.85):
    """B = riduci; C = B senza righe-rumore (meno di 3 parole vere, fuori da computo ed elenco prezzi);
    D = C senza frasi QUASI standard (pezzi da 5 parole presenti per >= quota in >= 6 gare dell'archivio)."""
    testo, s = riduci(cig)
    c_out, d_out = [], []
    for blocco in testo.split("\n\n##### DOCUMENTO: ")[1:]:
        testa, _, corpo = blocco.partition("\n")
        calcolo = "tipo computo" in testa or "tipo elenco_prezzi" in testa
        rc, rd = [], []
        for r, _ in frasi(corpo):
            if not calcolo and len(re.findall(r"[A-Za-zÀ-ÿ]{4,}", r)) < 3:
                continue
            rc.append(r)
            if not re.search(r"\d", r) and not CHIAVE.search(r):
                p = Q.pezzi(r)
                if len(p) >= 3 and sum(h in comuni for h in p) >= quota * len(p):
                    continue
            rd.append(r)
        c_out.append("##### " + testa + "\n" + "\n".join(rc))
        d_out.append("##### " + testa + "\n" + "\n".join(rd))
    return s, testo, "\n".join(c_out), "\n".join(d_out)


def sopravvive(rif, testo):
    rid = [{"nome": "x", "testo": testo}]
    rid[0]["_n"], rid[0]["_c"] = R.norm(testo), R.compatto(testo)
    cit = [c["testo"] for c in rif["citazioni"] if c["trovata"]]
    nums = [e["n"] for f in rif["fatti"] for e in f["numeri"] if e["trovato"]]
    nums += [x["n"] for x in rif["numeri_descrizione_lavori"] if x["trovato"]]
    nums = list(dict.fromkeys(nums))
    perse = [("citazione", c) for c in cit if not R.trova_citazione(c, rid)[0]]
    perse += [("cifra", n) for n in nums if not R.trova_numero(n, rid)]
    return len(cit) + len(nums), perse


def rapporto_token():
    """caratteri per token di input, dalle letture Haiku già pagate (testo intero)."""
    car = tok = 0
    for f in glob.glob("prove_api/*/costo.json"):
        cig = f.split("/")[1]
        c = json.load(open(f))
        n = riduci(cig)[1]["dopo"]
        if n and c.get("lettura"):
            car += n
            tok += c["lettura"][0]
    return car / tok if tok else 3.5


def main():
    cpt = rapporto_token()
    comuni, ngare = Q.indice()
    righe = ["# Misura della riduzione sul set di riferimento (8 gare Codimar)", "",
             f"Archivio per le frasi standard: {ngare} gare. Caratteri per token (testo già ridotto, letture pagate): {cpt:.2f}", "",
             "Strati: A = testo intero · B = riduci.py (già in produzione) · C = B senza righe-rumore · "
             "D = C senza frasi quasi standard", "",
             "| CIG | A | B | C | D | fatti verificati | persi B | persi C | persi D |",
             "|---|---:|---:|---:|---:|---:|---|---|---|"]
    tot = [0, 0, 0, 0]
    elenco = {"B": [], "C": [], "D": []}
    for cig in R.CODIMAR_8:
        rif = json.load(open(f"{R.OUT}/{cig}.json"))
        s, b, c, d = strati(cig, comuni)
        lun = [s["prima"], len(b), len(c), len(d)]
        tot = [x + y for x, y in zip(tot, lun)]
        esiti = {}
        for nome, t in (("B", b), ("C", c), ("D", d)):
            n, perse = sopravvive(rif, t)
            esiti[nome] = perse
            elenco[nome] += [(cig, *p) for p in perse]
        righe.append(f"| {cig} | {lun[0]:,} | {lun[1]:,} | {lun[2]:,} | {lun[3]:,} | {n} | "
                     + " | ".join(str(len(esiti[k])) for k in "BCD") + " |")
    righe.append(f"| **Totale** | {tot[0]:,} | {tot[1]:,} | {tot[2]:,} | {tot[3]:,} | | | | |")
    righe += ["", f"Token di input stimati per la lettura Haiku: B {tot[1] / cpt:,.0f} · C {tot[2] / cpt:,.0f} · "
              f"D {tot[3] / cpt:,.0f}", ""]
    for k in "BCD":
        righe.append(f"## Fatti persi con lo strato {k}: {len(elenco[k])}")
        righe += [f"- {c} · {t}: «{x}»" for c, t, x in elenco[k]] + [""]
    open(f"{R.OUT}/MISURA_RIDUZIONE.md", "w").write("\n".join(righe) + "\n")
    print("\n".join(righe))


if __name__ == "__main__":
    main()
