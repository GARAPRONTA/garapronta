"""Riprova dei documenti su richiesta (19/12/2026).

Due modi di partire (workflow "Documenti di una gara (subito)"):
  - a mano su GitHub (Run workflow) con giorno e CIG;
  - pubblicando righe nel file richieste/riprova.txt, una per gara: "GG/MM/AAAA CIG" (es. "18/12/2026 BE4FD6AD7A").
Sicurezza: si accettano SOLO righe nel formato esatto giorno + CIG di 10 caratteri (lettere maiuscole e cifre);
tutto il resto viene scartato e non arriva mai a un comando. Al massimo 20 gare per volta.
Dopo il giro il file viene svuotato e l'esito di ogni gara va in richieste/esito.txt.
"""
import glob, json, os, re, subprocess, sys
from collections import defaultdict
from datetime import datetime

RIGA = re.compile(r"^\s*(\d{2}/\d{2}/\d{4})\s+([A-Z0-9]{10})\s*$")
MAX = 20


def richieste():
    out = []
    data, cig = os.environ.get("IN_DATA", ""), os.environ.get("IN_CIG", "")
    if data or cig:                                       # partenza a mano
        for c in re.split(r"[,\s]+", cig.strip()):
            m = RIGA.match(f"{data.strip()} {c}")
            if m:
                out.append(m.groups())
    elif os.path.exists("richieste/riprova.txt"):        # partenza dal file
        for r in open("richieste/riprova.txt", encoding="utf-8"):
            m = RIGA.match(r)
            if m:
                out.append(m.groups())
            elif r.strip() and not r.lstrip().startswith("#"):
                print("riga scartata (formato non valido):", r.strip()[:60])
    ok = []
    for d, c in dict.fromkeys(out):
        try:
            datetime.strptime(d, "%d/%m/%Y")
            ok.append((d, c))
        except ValueError:
            print("data non valida scartata:", d)
    return ok[:MAX]


def main():
    lista = richieste()
    if not lista:
        print("nessuna richiesta valida")
        return
    per_giorno = defaultdict(list)
    for d, c in lista:
        per_giorno[d].append(c)
    for d, cigs in per_giorno.items():
        print(f"== {d}: {', '.join(cigs)}", flush=True)
        subprocess.run([sys.executable, "pipeline/documenti.py"], env={**os.environ, "DATA": d, "SOLO_CIG": ",".join(cigs)},
                       timeout=2400)
    righe = [f"Esito della riprova del {datetime.now():%d/%m/%Y %H:%M} (UTC)"]
    for d, c in lista:
        g = datetime.strptime(d, "%d/%m/%Y")
        r = {}
        try:
            r = next((x for x in json.load(open(f"testi/{g:%Y/%m/%d}/rapporto.json")) if x.get("cig") == c), {})
        except Exception:
            pass
        righe.append(f"{d} {c}: {r.get('esito', 'nessun risultato')} · metodo {r.get('metodo', '-')} · file {r.get('file', 0)} · "
                     f"elencati {r.get('elencati', '-')} · stato portale {r.get('stato_portale') or '-'} · scadenza {r.get('scadenza_portale') or '-'}")
        for k, t in (("traccia", "GitHub"), ("traccia_server", "server italiano")):
            for x in r.get(k) or []:
                righe.append(f"    [{t}] {x}")
    os.makedirs("richieste", exist_ok=True)
    open("richieste/esito.txt", "w", encoding="utf-8").write("\n".join(righe) + "\n")
    open("richieste/riprova.txt", "w", encoding="utf-8").write("# una riga per gara: GG/MM/AAAA CIG (es. 18/12/2026 BE4FD6AD7A)\n")
    print("\n".join(righe))


if __name__ == "__main__":
    main()
