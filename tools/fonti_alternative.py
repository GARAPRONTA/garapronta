"""Per le gare su Traspare e MEPA (che bloccano i programmi) cerca dove altro l'ente pubblica i documenti:
codice fiscale e link della sezione A dell'avviso ANAC, sito istituzionale dall'Indice PA (open data), avviso TED.
Scrive indici/ipa_siti.json.gz (codice fiscale -> sito) e diag/alternative.json."""
import csv, gzip, io, json, glob, re, sys, urllib.request
sys.path.insert(0, "pipeline")
import garapronta as g

UA = "Mozilla/5.0 (X11; Linux x86_64) GaraPronta"
def get(u, t=120):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"user-agent": UA}), timeout=t).read()

# 1) Indice PA: enti con sito istituzionale (open data, CC BY 4.0)
siti = {}
for u in ["https://indicepa.gov.it/ipa-dati/datastore/dump/d09adf99-dc10-4349-8c53-27b1e5aa97b6?format=csv",
          "https://indicepa.gov.it/ipa-dati/dataset/502ff370-1b2c-4310-94c7-f39ceb7100b3/resource/d09adf99-dc10-4349-8c53-27b1e5aa97b6/download/enti.csv"]:
    try:
        testo = get(u, 300).decode("utf-8-sig", "ignore")
        for r in csv.DictReader(io.StringIO(testo)):
            cf = (r.get("Codice_fiscale_ente") or r.get("Codice_Fiscale_Ente") or "").strip()
            sito = (r.get("Sito_istituzionale") or r.get("sito_istituzionale") or "").strip()
            if cf and sito:
                siti[cf] = sito if sito.startswith("http") else "https://" + sito
        print("IPA:", len(siti), "enti con sito", flush=True)
        if siti:
            break
    except Exception as e:
        print("IPA non disponibile da", u[:60], e, flush=True)
if siti:
    json.dump(siti, gzip.open("indici/ipa_siti.json.gz", "wt"))

# 2) le gare perse su Traspare/MEPA
perse = {}
for f in glob.glob("testi/2026/*/*/rapporto.json"):
    gg = "/".join(reversed(f.split("/")[1:4]))
    for r in json.load(open(f)):
        if r["esito"] != "ok" and ("traspare.com" in r["url"] or "acquistinretepa" in r["url"]):
            perse[r["cig"]] = (gg, r["url"])
out = {}
def http_di(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from http_di(v, f"{path}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from http_di(v, f"{path}[{i}]")
    elif isinstance(x, (str, int)):
        yield path, str(x)
for gg in sorted({v[0] for v in perse.values()}):
    for a in g.scarica(gg):
        s = json.dumps(a)
        for cig in [c for c in perse if c in s]:
            t = ((a.get("templates") or [{}])[0] or {}).get("template") or {}
            A = g.sezione(t, "A")
            campi = dict(http_di(A))
            cf = next((v for k, v in campi.items() if "codice_fiscale" in k and re.fullmatch(r"\d{11}", v or "")), "")
            out[cig] = {"giorno": gg, "url": perse[cig][1], "ente": g.trova(A, "denominazione_amministrazione"), "cf": cf,
                        "sito_ipa": siti.get(cf, ""), "link_A": {k: v for k, v in campi.items() if re.search(r"https?://|www\.", v)},
                        "ted": (t.get("metadata") or {}).get("link_eform_ted")}
json.dump(out, open("diag/alternative.json", "w"), ensure_ascii=False, indent=1)
print("gare:", len(out), "con sito IPA:", sum(1 for v in out.values() if v["sito_ipa"]), "con TED:", sum(1 for v in out.values() if v["ted"]))
