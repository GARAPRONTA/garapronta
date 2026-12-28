"""Stessa diagnosi di diag_dpa.py, ma dal nostro server italiano: una sola gara pubblica, due richieste, presentandosi come GaraPronta.
Serve a capire se la paginetta finta "200 OK" arriva a tutti i programmi o solo a chi chiama dall'estero. Non aggira niente."""
import re, time, urllib.request
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36 GaraPronta/1.0 (+https://garapronta.github.io/garapronta/)"
out = ["Dal server italiano. Si presenta come: " + UA, ""]
for u in ("https://portidiroma.acquistitelematici.it/tender/1122", "https://portidiroma.acquistitelematici.it/tender/publications/1122"):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "it-IT,it;q=0.9"}), timeout=40)
        t = r.read().decode("utf-8", "ignore"); ti = re.search(r"<title[^>]*>(.*?)</title>", t, re.S)
        out.append(f"{u}\n   stato {r.status} · {len(t)} caratteri · titolo: {(ti.group(1).strip()[:80] if ti else '-')}\n   pagina finta '200 OK': {'SÌ' if len(t) < 1500 and '200 OK' in t else 'no'}"
                   f" · elenco pubblicazioni: {'sì' if 'dms-tender-fe-list' in t else 'no'} · moduli: {len(set(re.findall(r'/tender/moduli/[^\"]+', t)))}")
    except Exception as e:
        out.append(f"{u}\n   errore {e!r}"[:300])
    time.sleep(8)
open("diag_dpa.txt", "w").write("\n".join(out) + "\n")
