"""Dati di zona per l'anteprima con la partita IVA: g/zona/<regione>.json.
Servono quando l'impresa sceglie da sé le categorie (per esempio chi non ha la SOA):
  - "conc": chi vince più gare per provincia e categoria  {"ROMA|OG3": {"n", "diversi", "top": [{"v", "n"}]}}
  - "enti": chi affida più lavori senza bando per categoria {"OG3": [{"ente", "prov", "dir", "neg", "val", "mese", "rot", "elenco", "piatt"}]}
Fonti: indici/ribassi.json.gz (concorrenza) e la mappa degli enti (indici/mappa_enti.json.gz + enti_web.json.gz). Solo dati pubblici ANAC."""
import gzip, json, os, re, sys
sys.path.insert(0, "pipeline")
import garapronta as g

REGIONI = ["Abruzzo", "Basilicata", "Calabria", "Campania", "Emilia-Romagna", "Friuli-Venezia Giulia", "Lazio", "Liguria", "Lombardia",
           "Marche", "Molise", "Piemonte", "Puglia", "Sardegna", "Sicilia", "Toscana", "Trentino-Alto Adige", "Umbria", "Valle d'Aosta", "Veneto"]
CATS = ["OG1", "OG2", "OG3", "OG4", "OG5", "OG6", "OG7", "OG8", "OG9", "OG10", "OG11", "OG12", "OG13", "OS1", "OS2-A", "OS2-B", "OS3", "OS4",
        "OS5", "OS6", "OS7", "OS8", "OS9", "OS10", "OS11", "OS12-A", "OS12-B", "OS13", "OS14", "OS16", "OS17", "OS18-A", "OS18-B", "OS19",
        "OS20-A", "OS20-B", "OS21", "OS22", "OS23", "OS24", "OS25", "OS26", "OS27", "OS28", "OS29", "OS30", "OS31", "OS32", "OS34", "OS35"]

conc = json.load(gzip.open("indici/ribassi.json.gz", "rt")).get("conc", {})

# affidamenti diretti di lavori degli ultimi 12 mesi (avvisi ANAC salvati ogni giorno): chi li prende, per regione e categoria
import glob
from collections import Counter, defaultdict
from datetime import date, timedelta
da = (date.today() - timedelta(days=365)).isoformat()
diretti = defaultdict(lambda: defaultdict(Counter))      # regione -> categoria -> impresa
tot_d = defaultdict(Counter)
NOMI = {}
for f in sorted(glob.glob("data/20*/*/*.json.gz")):
    if "-".join(f.split("/")[1:3]) < da[:7]:
        continue
    try:
        avvisi = json.load(gzip.open(f, "rt"))
    except Exception:
        continue
    for a in avvisi:
        if a.get("tipologia") != "AFFIDAMENTI_DIRETTI_SOTTO_SOGLIA":
            continue
        for it in a.get("items") or []:
            if (it.get("natura") or "").lower() != "lavori" or not it.get("aggiudicatari"):
                continue
            r = g._COMUNI.get(g._norm(it.get("istat") or "")) if it.get("istat") else None
            if not r:
                continue
            ag = it["aggiudicatari"][0]
            chiave = re.sub(r"^IT", "", (ag.get("cf") or "").strip().upper()) or re.sub(r"[^A-Z0-9]", "", (ag.get("nome") or "").upper())
            NOMI.setdefault(chiave, re.sub(r"\s+", " ", (ag.get("nome") or "").strip())[:70])      # stessa impresa = stesso codice fiscale
            for c in it.get("cat") or []:
                c = re.sub(r"\s+", "", c.upper())
                diretti[r][c][chiave] += 1
                tot_d[r][c] += 1
os.makedirs("g/zona", exist_ok=True)
for reg in REGIONI:
    out = {"generato": None, "conc": {}, "enti": {}}
    for k, v in conc.items():
        sig, prov, cat = (k.split("|") + ["", "", ""])[:3]
        if sig != "P":
            continue
        r = g._COMUNI.get(g._norm(prov))
        if r and g._norm(r).replace(" ", "") == g._norm(reg).replace(" ", ""):
            out["conc"][f"{prov}|{cat}"] = {"n": v.get("n"), "diversi": v.get("diversi"), "top": (v.get("top") or [])[:5]}
    for cat in CATS:
        try:
            enti = g.enti_bersaglio(reg, [cat], 12)
        except Exception:
            enti = []
        if enti:
            out["enti"][cat] = [{"ente": g.titolo_ente(e["ente"]), "prov": g.titolo_ente(e.get("prov") or ""), "dir": e["dir"], "neg": e["neg"],
                                 "val": round(e.get("val") or 0), "mese": e.get("mese"), "rot": g.frase_rotazione(e),
                                 "elenco": (e["elenchi"][0].get("link") if e.get("elenchi") else None), "piatt": e.get("piatt")} for e in enti]
    rk = next((r for r in diretti if g._norm(r).replace(" ", "") == g._norm(reg).replace(" ", "")), None)
    out["diretti"] = {c: {"n": tot_d[rk][c], "diversi": len(cnt), "top": [{"v": NOMI.get(v, v), "n": n} for v, n in cnt.most_common(5)]}
                      for c, cnt in (diretti[rk].items() if rk else [])}
    out["generato"] = date.today().isoformat()
    json.dump(out, open(f"g/zona/{g.slug(reg)}.json", "w"), ensure_ascii=False, separators=(",", ":"))
    print(reg, "concorrenza:", len(out["conc"]), "· categorie con enti:", len(out["enti"]), "· categorie con diretti:", len(out["diretti"]))
