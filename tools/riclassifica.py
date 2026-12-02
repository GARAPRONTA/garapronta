"""Promuove a bando/disciplinare i documenti salvati come "altro" SOLO nei casi verificati uno per uno:
  - bando ufficiale europeo (TED / eForms): "See the notice on TED website", "..._Validato.pdf" con "Bando di gara";
  - "RIEPILOGO DATI PRINCIPALI GARA" della Stazione Unica Appaltante (es. SUA Frosinone): è il bando della gara;
  - nome del file che dice disciplinare / bando di gara (anche con refusi: "discplinare").
Nessun'altra promozione: un documento promosso per sbaglio farebbe sembrare completa una gara che non lo è."""
import glob, gzip, json, re

ESCLUSI = re.compile(r"faq|chiariment|rispost|quesit|determin|verbale|rettifica|modul|modello|allegat|patto|schema", re.I)


def nuovo_tipo(nome, testo):
    if ESCLUSI.search(nome):
        return None
    testa = re.sub(r"\s+", " ", testo[:8000])
    if re.search(r"d[ia]?s?c?i?pl[i]?nare[\s._-]*di[\s._-]*gara", nome, re.I):
        return "disciplinare"
    if re.search(r"bando[\s._-]*di[\s._-]*gara", nome, re.I):
        return "bando"
    if testa[:300].strip().startswith("See the notice on TED website") and re.search(r"Gara|Bando", testa[:400]):
        return "bando"
    if re.search(r"_Validato\.pdf$", nome) and re.search(r"Bando di gara", testa[:1500]):
        return "bando"
    if re.search(r"RIEPILOGO DATI PRINCIPALI GARA", testa[:1500]):
        return "bando"
    return None


cambi = 0
for f in sorted(glob.glob("testi/*/*/*/*/testi.json.gz")):
    try:
        dd = json.load(gzip.open(f, "rt"))
    except Exception:
        continue
    mod = False
    for d in dd:
        if d.get("tipo") not in ("altro", None):
            continue
        n = nuovo_tipo(d.get("nome", "").split("/")[-1], d.get("testo") or "")
        if n:
            print(f"{f.split('/')[-2]} altro -> {n}: {d.get('nome', '')[-60:]}")
            d["tipo"], mod = n, True
            cambi += 1
    if mod:
        with gzip.open(f, "wt") as o:
            json.dump(dd, o, ensure_ascii=False)
print("documenti riclassificati:", cambi)
