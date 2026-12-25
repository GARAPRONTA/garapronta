"""Riprova le gare non lette dei 6 giorni precedenti: molti enti caricano i documenti qualche giorno dopo l'avviso.
Si riprovano anche le gare "riservate agli invitati": una pagina chiusa può diventare pubblica dopo qualche giorno
(caso Cappelle sul Tavo, 19/12/2026: segnata riservata, poi documenti pubblici e gara annullata sul portale)."""
import sys
sys.path.insert(0, "pipeline")
from documenti import _nostra
import gzip, json, os, subprocess, sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

oggi = datetime.now(ZoneInfo("Europe/Rome"))
sys.path.insert(0, "tools")
import abbonati as A
for n in range(1, 46):
    d = oggi - timedelta(days=n)
    if n > 7 and (n - oggi.toordinal()) % 4:      # dopo la prima settimana una volta ogni 4 giorni, fino a 45 giorni o alla scadenza (Cagliari: documenti usciti 3 giorni dopo l'avviso)
        continue
    f, dati = f"testi/{d:%Y/%m/%d}/rapporto.json", f"data/{d:%Y/%m/%d}.json.gz"
    rapporto = json.load(open(f)) if os.path.exists(f) else []
    falliti = [r["cig"] for r in rapporto if r["esito"] != "ok"]
    # gare mai provate (il giro di quel giorno si è interrotto, come il 22/12/2026): un lotto per avviso, vengono per prime
    visti, mai = {r["cig"] for r in rapporto}, []
    if os.path.exists(dati):
        for a in json.load(gzip.open(dati, "rt")):
            if a.get("tipo") != "avviso" or a.get("tipologia") not in ("BANDI", "INDAGINI_DI_MERCATO_SOTTO_SOGLIA", "INDAGINI_DI_MERCATO_PARI_O_SOPRA_SOGLIA") or not a.get("link"):
                continue
            lotti = [i["cig"] for i in a.get("items") or [] if i.get("cig") and _nostra(a, i)]
            if lotti and not any(c in visti for c in lotti):
                mai.append(lotti[0])
    falliti = mai + falliti
    if falliti and os.path.exists(dati):          # le gare già scadute o chiuse non si riprovano più
        vive = {i["cig"] for a in json.load(gzip.open(dati, "rt")) for i in a.get("items") or [] if i.get("cig") and A.aperta(a, i, f"{d:%Y/%m/%d}")}
        falliti = [c for c in falliti if c in vive]
    if not falliti:
        continue
    print(f"== Riprovo {len(falliti)} gare del {d:%d/%m/%Y}", flush=True)
    subprocess.run([sys.executable, "pipeline/documenti.py"],
                   env={**os.environ, "DATA": f"{d:%d/%m/%Y}", "SOLO_CIG": ",".join(falliti)}, timeout=6000)
