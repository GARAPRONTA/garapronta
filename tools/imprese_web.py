"""Divide indici/imprese.json.gz in piccoli file per il sito: g/imp/<prime 3 cifre della partita IVA>.json.
La home li legge quando un'impresa scrive la sua partita IVA. Solo dati d'impresa pubblici (ANAC)."""
import gzip, json, os, shutil
src = "indici/imprese.json.gz"
if not os.path.exists(src):
    raise SystemExit("manca " + src)
d = json.load(gzip.open(src, "rt"))
shutil.rmtree("g/imp", ignore_errors=True)
os.makedirs("g/imp", exist_ok=True)
import sys
sys.path.insert(0, "pipeline")
import garapronta as g
sistemate = 0
for cf, x in d["imprese"].items():     # regione dalla provincia della sede (i dati CIG a volte dicono "CENTRALE")
    r = g._COMUNI.get(g._norm(x.get("prov") or ""))
    if r and (not x.get("reg") or "CENTRAL" in (x.get("reg") or "").upper() or x["reg"].upper() != r.upper()):
        x["reg"] = r
        sistemate += 1
print("regioni sistemate dalla provincia:", sistemate)

# ---- aggiornamento fino a ieri: gli esiti pubblicati ogni giorno sulla Pubblicità legale ANAC (archivio data/AAAA/MM/GG.json.gz).
#      I file ANAC delle aggiudicazioni arrivano solo fino a fine 2025: qui si aggiungono i contratti dopo, senza doppioni (stesso CIG).
import glob, re
APP = re.compile(r"CONTRATT[OI] (APPLICATIV|ATTUATIV|SPECIFIC)|ORDINATIVO", re.I)
AQ = re.compile(r"ACCORDO QUADRO", re.I)
pvl, ultimo = {}, None
for f in sorted(glob.glob("data/20*/*/*.json.gz")):
    try:
        avvisi = json.load(gzip.open(f, "rt"))
    except Exception:
        continue
    if avvisi:
        ultimo = "-".join(f.split("/")[1:4])[:10].replace(".json.gz", "")
    for a in avvisi:
        if a.get("tipologia") not in ("RISULTATI", "AFFIDAMENTI_DIRETTI_SOTTO_SOGLIA"):
            continue
        for it in a.get("items") or []:
            if (it.get("natura") or "").lower() != "lavori" or not it.get("cig"):
                continue
            soggetti = {s.get("cf") for s in it.get("aggiudicatari") or [] if s.get("cf")}
            testo = (it.get("descr") or "") + " " + (a.get("titolo") or "")
            app = bool(APP.search(testo))
            tipo = "app" if app else "aq" if AQ.search(testo) else "rti" if len(soggetti) > 1 else ""
            for cf in soggetti:
                cf = re.sub(r"^IT", "", cf.strip().upper())
                if cf in d["imprese"]:
                    pvl.setdefault(cf, {})[it["cig"]] = {"d": (a.get("pubblicato") or "")[:10], "e": (a.get("ente") or "")[:60],
                        "o": (it.get("descr") or a.get("titolo") or "")[:110], "i": round(it.get("vincente") or it.get("valore") or 0),
                        "r": 0, "t": tipo, "fonte": "pvl"}
aggiunti = 0
for cf, x in d["imprese"].items():
    v = x.get("vinte")
    gia = set((v or {}).pop("cig", []) or [])
    nuovi = [r for c, r in (pvl.get(cf) or {}).items() if c not in gia]
    if not nuovi:
        if v:
            v["fino"] = ultimo
        continue
    if not v:
        v = x["vinte"] = {"n": 0, "soli": 0, "rti": 0, "aq": 0, "app": 0, "tot": 0, "tot_rti": 0, "rib": None, "enti": [], "ultime": []}
    for r in nuovi:
        t = r["t"]
        if t == "app":
            v["app"] = (v.get("app") or 0) + 1
            continue
        v["n"] = (v.get("n") or 0) + 1
        if t == "aq":
            v["aq"] = (v.get("aq") or 0) + 1
        elif t == "rti":
            v["rti"] = (v.get("rti") or 0) + 1; v["tot_rti"] = (v.get("tot_rti") or 0) + r["i"]
        else:
            v["soli"] = (v.get("soli") or 0) + 1; v["tot"] = (v.get("tot") or 0) + r["i"]
    v["ultime"] = sorted([u for u in (v.get("ultime") or []) + nuovi if u.get("t") != "app"], key=lambda u: u.get("d") or "", reverse=True)[:8]
    v["fino"] = ultimo
    aggiunti += len(nuovi)
anno = (ultimo or "")[:4]
for cf, x in d["imprese"].items():
    v = x.get("vinte")
    if v:
        v.pop("cig", None)
        v["anno"] = sum(1 for r in (pvl.get(cf) or {}).values() if r["d"].startswith(anno) and r["t"] != "app")
print("contratti aggiunti dalla Pubblicità legale:", aggiunti, "· archivio fino al", ultimo)
gruppi = {}
for cf, x in d["imprese"].items():
    gruppi.setdefault(cf[:3], {})[cf] = x
for k, v in gruppi.items():
    json.dump({"generato": d["generato"], "imprese": v}, open(f"g/imp/{k}.json", "w"), ensure_ascii=False, separators=(",", ":"))
print("file", len(gruppi), "imprese", len(d["imprese"]))
