"""Unisce i registri dei download (testi/AAAA/MM/GG/rapporto.json) con quelli già su GitHub prima di spedire.

Due processi che girano insieme (giro degli abbonati e ripresa di una singola gara) scrivono lo stesso registro: senza
unione l'ultimo che arriva cancella le righe dell'altro e le gare tornano "mai provati" pur avendo i documenti.
Regola: per ogni gara si tiene la riga migliore (documenti ok, meno documenti mancanti; a parità la più recente); nessuna riga si perde.
Uso: python tools/unisci_rapporti.py  (dopo git fetch origin main, prima del commit)
"""
import gzip
import json
import os
import subprocess


def _bonta(r):
    return (r.get("esito") == "ok", -(r.get("mancanti") or 0))      # a parità vince la riga più recente (quella locale)


def unisci(remoto, locale):
    per = {}
    ordine = []
    for r in remoto + locale:
        c = r.get("cig")
        if c not in per:
            ordine.append(c)
            per[c] = r
        elif _bonta(r) >= _bonta(per[c]):
            per[c] = {**per[c], **r}     # i dati che la riga nuova non ha (es. scritta da una versione vecchia) restano
        else:
            per[c] = {**r, **per[c]}
    return [per[c] for c in ordine]


def unisci_testi():
    """Stessa regola per i documenti letti: se su GitHub c'è una versione con documenti che qui mancano, si aggiungono.
    Il 23/12/2026 un giro vecchio ha rimesso 13 documenti al posto degli 81 di Casoli. Un documento letto non si perde mai."""
    nomi = set()
    for cmd in (["git", "diff", "--name-only", "origin/main", "--", "testi"], ["git", "ls-files", "-m", "-o", "--exclude-standard", "testi"]):
        nomi |= {x for x in subprocess.run(cmd, capture_output=True, text=True).stdout.split("\n") if x.endswith((".json.gz",))}
    for p in sorted(nomi):
        r = subprocess.run(["git", "show", f"origin/main:{p}"], capture_output=True)
        if r.returncode != 0:
            continue
        try:
            remoto = json.loads(gzip.decompress(r.stdout))
            locale = json.load(gzip.open(p, "rt")) if os.path.exists(p) else []
        except Exception as e:
            print("  testi non confrontati", p, repr(e)[:80])
            continue
        if not isinstance(remoto, list) or not isinstance(locale, list):
            continue
        qui = {d.get("nome") for d in locale if isinstance(d, dict)}
        mancano = [d for d in remoto if isinstance(d, dict) and d.get("nome") not in qui]
        if mancano:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with gzip.open(p, "wt", encoding="utf-8") as f:
                json.dump(locale + mancano, f, ensure_ascii=False)
            print(f"  {p}: rimessi {len(mancano)} documenti già letti da un altro giro")


def unisci_dizionari():
    """Riassunti e punti da chiarire ({CIG: ...} per giorno): unione a tre vie, gara per gara. Se un altro giro ha scritto o cambiato una
    gara che qui non è stata toccata, vale la sua (il 23/12/2026 le analisi Rai erano sparite così)."""
    base = subprocess.run(["git", "merge-base", "HEAD", "origin/main"], capture_output=True, text=True).stdout.strip()
    nomi = subprocess.run(["git", "diff", "--name-only", "origin/main", "--", "resoconti", "coerenza2"], capture_output=True, text=True).stdout.split("\n")

    def leggi(v, p):
        r = subprocess.run(["git", "show", f"{v}:{p}"], capture_output=True, text=True)
        return json.loads(r.stdout) if r.returncode == 0 else {}
    for p in sorted(x for x in nomi if x.endswith(".json")):
        try:
            rem, vecchio = leggi("origin/main", p), leggi(base, p) if base else {}
            loc = json.load(open(p)) if os.path.exists(p) else {}
        except Exception as e:
            print("  non unito", p, repr(e)[:80])
            continue
        if not all(isinstance(x, dict) for x in (rem, vecchio, loc)):
            continue
        n = 0
        for c, x in rem.items():
            if loc.get(c) == x or loc.get(c) != vecchio.get(c):       # uguale, oppure cambiata (o tolta) apposta in questo giro
                continue
            loc[c] = x
            n += 1
        if n:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            json.dump(loc, open(p, "w"), ensure_ascii=False, indent=1)
            print(f"  {p}: prese {n} gare da un altro giro")


def main():
    unisci_testi()
    unisci_dizionari()
    nomi = subprocess.run(["git", "ls-files", "-m", "-o", "--exclude-standard", "testi/*/*/*/rapporto.json"],
                          capture_output=True, text=True).stdout.split()
    nomi += subprocess.run(["git", "diff", "--name-only", "origin/main", "--", "testi/*/*/*/rapporto.json"],
                           capture_output=True, text=True).stdout.split()
    for p in sorted(set(nomi)):
        r = subprocess.run(["git", "show", f"origin/main:{p}"], capture_output=True, text=True)
        if r.returncode != 0:
            continue
        try:
            remoto, locale = json.loads(r.stdout), json.load(open(p))
        except Exception:
            continue
        nuovo = unisci(remoto, locale)
        if nuovo != locale:
            json.dump(nuovo, open(p, "w"), ensure_ascii=False, indent=1)
            print(f"{p}: unite {len(remoto)} righe di GitHub e {len(locale)} locali -> {len(nuovo)}")


if __name__ == "__main__":
    main()
