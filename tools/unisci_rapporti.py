"""Unisce i registri dei download (testi/AAAA/MM/GG/rapporto.json) con quelli già su GitHub prima di spedire.

Due processi che girano insieme (giro degli abbonati e ripresa di una singola gara) scrivono lo stesso registro: senza
unione l'ultimo che arriva cancella le righe dell'altro e le gare tornano "mai provati" pur avendo i documenti.
Regola: per ogni gara si tiene la riga migliore (documenti ok, meno documenti mancanti; a parità la più recente); nessuna riga si perde.
Uso: python tools/unisci_rapporti.py  (dopo git fetch origin main, prima del commit)
"""
import json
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


def main():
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
