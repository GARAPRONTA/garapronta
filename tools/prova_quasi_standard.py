"""PROVA (3/12/2026), non tocca la pipeline: quanto testo resta al lettore e se le scoperte vere sopravvivono.

Strati, tutti codice (zero token):
  1. riduci.py: frasi identiche in >=6 gare, doppioni nella gara, righe di soli numeri
  2. rumore: righe con meno di 3 parole vere (tavole, tabulati di calcolo); computo ed elenco prezzi esclusi
  3. QUASI standard: frasi senza cifre né parole chiave i cui pezzi da 5 parole compaiono quasi tutti (>=85%)
     in almeno 6 gare diverse dell'archivio (stesso testo tipo con qualche parola cambiata)
Controllo di sicurezza: ogni citazione delle scoperte già verificate (coerenza2 + discordanze trovate nel test
alla cieca) deve restare nel testo che arriva al lettore. Se ne sparisce anche una, il filtro non va.
Uso: python3 tools/prova_quasi_standard.py CIG [CIG ...]
"""
import collections, glob, gzip, json, re, sys, zlib
sys.path.insert(0, "tools")
from riduci import riduci, frasi, CHIAVE

SOGLIA, CAMPIONE, N = 6, 4, 5
QUOTA = float(sys.argv[1]) if sys.argv[1].replace('.', '').isdigit() else 0.85   # 9 = strato 3 spento
PAROLA = re.compile(r"[a-zà-ÿ]+")
EXTRA = {  # discordanze vere trovate dal test alla cieca e verificate sugli originali
    "BDFA9C5CD2": ["saranno deferite, in via esclusiva, al Foro di Trento"],
    "BE0A810639": ["€ 589.200,00 finanziati con risorse regionali", "€ 589.200,00 finanziati con risorse provinciali",
                   "PROGRAMMA TRIENNALE OO.PP. 2025/2027"],
}


def pezzi(testo):
    w = PAROLA.findall(testo.lower())
    out = []
    for i in range(len(w) - N + 1):
        h = zlib.crc32(" ".join(w[i:i + N]).encode())
        if h % CAMPIONE == 0:
            out.append(h)
    return out


def indice():
    conta = collections.Counter()
    per_cig = collections.defaultdict(set)
    for f in glob.glob("testi/2026/*/*/*/testi.json.gz"):
        cig = f.split("/")[-2]
        for d in json.load(gzip.open(f)):
            for orig, _ in frasi(d.get("testo") or ""):
                if not re.search(r"\d", orig):
                    per_cig[cig].update(pezzi(orig))
    for s in per_cig.values():
        conta.update(s)
    return {h for h, n in conta.items() if n >= SOGLIA}, len(per_cig)


def norm(t):
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').lower()
    t = re.sub(r"-\s+", "", t)
    return re.sub(r"\s+", " ", t)


def citazioni(cig):
    out = []
    for f in glob.glob("coerenza2/2026/*/*.json"):
        d = json.load(open(f)).get(cig) or {}
        for voce in (d.get("ok") or []) + (d.get("chiarire") or []):
            out += [c["testo"] for c in voce.get("citazioni") or [] if c.get("testo")]
    return out + EXTRA.get(cig, [])


def prova(cig, comuni):
    testo, s = riduci(cig)
    tenuto, tolti_rumore, tolti_quasi = [], 0, 0
    for blocco in testo.split("\n\n##### DOCUMENTO: ")[1:]:
        testa, _, corpo = blocco.partition("\n")
        calcolo = "tipo computo" in testa or "tipo elenco_prezzi" in testa
        righe = []
        for r, _ in frasi(corpo):   # per FRASE, non per riga: una frase spezzata su due righe resta intera
            if not calcolo and len(re.findall(r"[A-Za-zÀ-ÿ]{4,}", r)) < 3:
                tolti_rumore += len(r); continue
            if not re.search(r"\d", r) and not CHIAVE.search(r):
                p = pezzi(r)
                if len(p) >= 3 and sum(h in comuni for h in p) >= QUOTA * len(p):
                    tolti_quasi += len(r); continue
            righe.append(r)
        tenuto.append(testa + "\n" + "\n".join(righe))
    finale = norm("\n".join(tenuto))
    originale = norm(" ".join(d.get("testo") or "" for f in glob.glob(f"testi/2026/*/*/{cig}/*.json.gz")
                              for d in json.load(gzip.open(f))))
    cit = citazioni(cig)
    nell_originale = [c for c in cit if norm(c) in originale]
    perse = [c for c in nell_originale if norm(c) not in finale]
    return s["prima"], s["dopo"], s["dopo"] - tolti_rumore, len(finale), len(cit), len(nell_originale), perse


if __name__ == "__main__":
    comuni, ngare = indice()
    print(f"archivio: {ngare} gare · pezzi comuni a >= {SOGLIA} gare: {len(comuni):,}")
    tot = collections.Counter()
    for cig in [a for a in sys.argv[1:] if not a.replace('.', '').isdigit()]:
        a, b, c, d, nc, no, perse = prova(cig, comuni)
        tot.update(dict(orig=a, s1=b, s2=c, fin=d, cit=no, perse=len(perse)))
        print(f"{cig}: originale {a:>11,} · riduci {b:>10,} · senza rumore {c:>10,} · senza quasi-standard {d:>10,} "
              f"(~{d // 4:,} token) · scoperte: {no - len(perse)}/{no} restano (citazioni totali {nc})")
        for p in perse:
            print("   PERSA:", p[:150])
    print(f"TOTALE: {tot['orig']:,} → {tot['fin']:,} caratteri (~{tot['fin'] // 4:,} token) · scoperte perse {tot['perse']}/{tot['cit']}")
