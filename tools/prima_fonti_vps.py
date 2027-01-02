"""Scarica dal server italiano, presentandosi come GaraPronta, gli elenchi pubblici del Ministero dell'Interno (dall'estero il sito non risponde).
Se il sito rifiuta, si ferma lì: nessun aggiramento. Salva in /opt/garapronta/anac/tmp/fonti/ e scrive un resoconto."""
import json, os, time, urllib.request
D = "/opt/garapronta/anac/tmp/fonti"
os.makedirs(D, exist_ok=True)
UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) elenchi pubblici dei contributi"}
log = open(f"{D}/esito.txt", "w")
for f in json.load(open("/opt/garapronta/prima_fonti.json")):
    for u in f.get("url", []):
        if "dait.interno.gov.it" not in u:
            continue
        p = f"{D}/{f['id']}.pdf"
        if os.path.exists(p) and os.path.getsize(p) > 20000 and time.time() - os.path.getmtime(p) < 15 * 86400:
            log.write(f"{f['id']} già presente {os.path.getsize(p)}\n"); continue
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180) as r:
                b = r.read()
            if b[:4] == b"%PDF":
                open(p, "wb").write(b); log.write(f"{f['id']} ok {len(b)}\n")
            else:
                log.write(f"{f['id']} non è un pdf ({len(b)} byte): {b[:80]!r}\n")
        except Exception as ex:
            log.write(f"{f['id']} rifiutato o errore: {repr(ex)[:160]}\n")
        time.sleep(3)
try:
    import re
    with urllib.request.urlopen(urllib.request.Request("https://www.halleyweb.com/c066065/mc/mc_p_ricerca.php", headers=UA), timeout=40) as r:
        t = r.read().decode("utf-8", "replace")
    i = max(t.find("mc_p_dettaglio"), 0)
    log.write("HALLEY campione " + str(len(t)) + " dettagli " + str(t.count("mc_p_dettaglio")) + "\nHTML:\n" + t[max(0, i - 1500): i + 3500] + "\nTESTO:\n" + re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", t, flags=re.S))[:3000] + "\nFORM:\n" + " | ".join(re.findall(r"<(?:form|input|select)[^>]*>", t))[:2500] + "\n")
except Exception as ex:
    log.write("HALLEY " + repr(ex)[:200] + "\n")
log.close(); print(open(f"{D}/esito.txt").read())
