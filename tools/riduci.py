"""Riduttore dei documenti di gara (prova, 3/12/2026).

Il programma legge OGNI riga di ogni documento; a Claude passa per intero tutto ciò che è specifico della gara.
Toglie solo:
  1. frasi STANDARD: identiche (a parte spazi e maiuscole) in molte gare diverse del nostro archivio
     (bando-tipo, PSC, schemi di contratto, moduli), e solo se NON contengono cifre né parole chiave;
  2. frasi già lette nella stessa gara (doppioni tra documenti, lotti, ripubblicazioni);
  3. righe di soli numeri/codici (tabulati, coordinate, nodi): restano tutte le righe che contengono parole.
Ogni scelta è prudente: nel dubbio la frase resta.

Uso:
  python3 tools/riduci.py corpus              # costruisce indici/frasi_standard.json.gz dall'archivio testi/
  python3 tools/riduci.py gara CIG [out.txt]  # testo ridotto di una gara + misura del risparmio
"""
import collections, glob, gzip, hashlib, json, re, sys

STD = "indici/frasi_standard.json.gz"
SOGLIA = 6           # una frase è "standard" se compare identica in almeno 6 gare diverse
# frasi che contengono queste parole restano SEMPRE: possono dire una cosa diversa in ogni gara
CHIAVE = re.compile(      # frasi-scelta del bando tipo: possono essere identiche in molte gare ma dire cose diverse
    r"sopralluog|obbligatori|facoltativ|ammess|consentit|vietat|subappalt|avvaliment|anticipazion|revision|inversione|"
    r"esclusione\s+automatica|economicamente\s+più\s+vantaggiosa|prezzo\s+più\s+basso|minor\s+prezzo|opzion|rinnov|"
    r"accordo\s+quadro|lott[oi]\b|garanzia\s+provvisoria|riduzion|penal|termin|scadenz|proroga|rettific|"
    r"https?://|www\.|@|\bnon\s+(è|sono|sarà|saranno|si|può|possono)\b|in\s+deroga|ad\s+eccezione|salvo", re.I)


def frasi(testo):
    """Spezza in frasi (o righe brevi). Restituisce (originale, chiave normalizzata)."""
    for blocco in re.split(r"\n\s*\n|\f", testo):
        for f in re.split(r"(?<=[.;:])\s+(?=[A-ZÀ-Ù0-9•\-–(])|\n(?=\s*[•\-–*]|\s*\d+[.)]\s|\s*[a-z]\)\s)", blocco):
            f = f.strip()
            if f:
                yield f, re.sub(r"\s+", " ", f.lower())


DATO = re.compile(r"\b\d{1,2}\s?:\s?\d{2}\b|\b\d{1,2}\s*:\s*$|\b\d{1,2}[/.-]\d{1,2}[/.-](19|20)?\d{2}\b|€|%")
ANNO = re.compile(r"\b20[2-3]\d\b")


def solo_numeri(riga):
    """Riga senza parole. Resta comunque se contiene un'ora, una data, € o %, o se è una riga breve con un anno:
    nelle tabelle (es. "Timing di gara") date e orari stanno su righe senza parole (corretto il 19/12/2026:
    prima si perdeva "2026 12:" e il lettore vedeva "23 dic. 00")."""
    if re.findall(r"[A-Za-zÀ-ú]{3,}", riga):
        return False
    return not (DATO.search(riga) or (len(riga.split()) <= 3 and ANNO.search(riga)))


def corpus():
    conta = collections.Counter()
    gare = glob.glob("testi/*/*/*/*/testi.json.gz")
    for f in gare:
        try:
            docs = json.load(gzip.open(f))
        except Exception:
            continue
        viste = set()
        for d in docs:
            for _, k in frasi(d.get("testo") or ""):
                if 40 <= len(k) <= 2000 and not re.search(r"\d", k) and not CHIAVE.search(k):
                    viste.add(hashlib.md5(k.encode()).hexdigest()[:16])
        conta.update(viste)
    std = sorted(h for h, n in conta.items() if n >= SOGLIA)
    json.dump({"soglia": SOGLIA, "gare": len(gare), "frasi": std}, gzip.open(STD, "wt"))
    print(f"gare nell'archivio: {len(gare)} · frasi standard (in almeno {SOGLIA} gare, senza cifre né parole chiave): {len(std)}")


def riduci(cig):
    std = set(json.load(gzip.open(STD, "rt"))["frasi"])
    docs = []
    for f in sorted(glob.glob(f"testi/*/*/*/{cig}/testi.json.gz")) + sorted(glob.glob(f"testi/*/*/*/{cig}/computo.json.gz")):
        docs += json.load(gzip.open(f))
    viste, out = set(), []
    stat = collections.Counter()
    for d in docs:
        t = d.get("testo") or ""
        stat["prima"] += len(t)
        tenute = []
        for orig, k in frasi(t):
            h = hashlib.md5(k.encode()).hexdigest()[:16]
            if h in viste:
                stat["doppioni"] += len(orig); continue
            viste.add(h)
            if h in std:
                stat["standard"] += len(orig); continue
            if solo_numeri(orig) and d.get("tipo") not in ("computo", "elenco_prezzi"):
                stat["solo_numeri"] += len(orig); continue
            tenute.append(orig)
        testo = "\n".join(tenute)
        stat["dopo"] += len(testo)
        out.append(f"\n\n##### DOCUMENTO: {d.get('nome','')} (tipo {d.get('tipo')}, {len(t)} caratteri originali)\n{testo}")
    return "".join(out), stat


if __name__ == "__main__":
    if sys.argv[1] == "corpus":
        corpus()
    else:
        testo, s = riduci(sys.argv[2])
        if len(sys.argv) > 3:
            open(sys.argv[3], "w").write(testo)
        print(f"{sys.argv[2]}: {s['prima']:,} → {s['dopo']:,} caratteri ({100 - 100 * s['dopo'] // max(1, s['prima'])}% in meno) · "
              f"standard {s['standard']:,} · doppioni {s['doppioni']:,} · solo numeri {s['solo_numeri']:,}")
