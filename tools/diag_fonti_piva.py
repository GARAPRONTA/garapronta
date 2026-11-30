"""Diagnosi: il registro europeo VIES risponde con nome e indirizzo? Si può chiamare dal browser (CORS)?"""
import json, urllib.request
out = []
for piva in ("00651720666", "01555340692"):
    for url, data in (("https://ec.europa.eu/taxation_customs/vies/rest-api/ms/IT/vat/" + piva, None),
                      ("https://ec.europa.eu/taxation_customs/vies/rest-api/check-vat-number",
                       json.dumps({"countryCode": "IT", "vatNumber": piva}).encode())):
        try:
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "Origin": "https://garapronta.github.io",
                                                                  "User-Agent": "GaraPronta/1.0 (garapronta@gmail.com)"})
            with urllib.request.urlopen(req, timeout=40) as r:
                out.append(f"{url[-40:]} {r.status} CORS={r.headers.get('Access-Control-Allow-Origin')} {r.read()[:400]!r}")
        except Exception as ex:
            out.append(f"{url[-40:]} ERRORE {ex}")
open("docs/diag/fonti_piva.txt", "w").write("\n".join(out))
print("\n".join(out))

# rev 2
