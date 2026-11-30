"""Confronto: quanti avvisi dichiara oggi l'API ANAC per ogni giorno, contro quanti ne abbiamo salvati."""
import gzip, json, os, urllib.request
from datetime import date, timedelta
API = "https://pubblicitalegale.anticorruzione.it/api/v0/avvisi"
out = []
for n in range(1, 22):
    d = date.today() - timedelta(days=n)
    g = d.strftime("%d/%m/%Y")
    try:
        with urllib.request.urlopen(f"{API}?dataPubblicazioneStart={g}&dataPubblicazioneEnd={g}&page=0&size=1", timeout=60) as r:
            j = json.load(r)
        api = j.get("totalElements")
    except Exception as ex:
        api = f"errore {ex}"
    f = f"data/{d:%Y/%m/%d}.json.gz"
    nostri = len(json.load(gzip.open(f, "rt"))) if os.path.exists(f) else "manca il file"
    out.append(f"{d} {d.strftime('%a')}  ANAC oggi: {api}  nostri: {nostri}")
open("docs/diag/completezza.txt", "w").write("\n".join(out))
print("\n".join(out))
