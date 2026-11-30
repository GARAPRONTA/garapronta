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
from collections import Counter
# stesse regole del server (tools/banca_vps.py): ordini dentro accordi quadro, importi plausibili, doppioni, date
AQ = re.compile(r"ACCORDO\s+QUADRO|A\.\s?Q\.|\bAQ\b", re.I)
ORD = re.compile(r"\b(ODL|ODA|ORDINATIVO)\b|\bORDINE\s+(DI\s+LAVOR|ATTUATIV|APPLICATIV)|ATTUATIVO\s+SU\s+CQ|\bAPPLICATIVO\s+N|CONTRATT[OI]\s+(APPLICATIV|ATTUATIV)", re.I)
LEGATO = re.compile(r"APPLICATIV|ATTUATIV|ADESIONE|IN EMISSIONE|\bSU\s+(L.)?A\.?\s?Q|DERIVAT|SPECIFIC|\bC\.?\s?A\.?\s*N|INCARICO", re.I)
EUR = {"I": 258e3, "II": 516e3, "III": 1033e3, "IIIBIS": 1.5e6, "IV": 2582e3, "IVBIS": 3.5e6, "V": 5165e3, "VI": 10329e3, "VII": 15494e3, "VIII": 1e12}
def cap(x):
    return max([EUR.get(re.sub(r"[\s-]", "", (c or "").upper()), 0) for _, c in x.get("soa") or []] or [0]) * 1.2
def chiave(u):
    n = lambda t: re.sub(r"[^A-Z]", "", (t or "").upper())
    return (n(u.get("e"))[:20], round(u.get("i") or 0), n(u.get("o"))[:40]) if u.get("i") else None
oggi = __import__("datetime").date.today().isoformat()
pvl, ultimo = {}, None
nuove = {}          # imprese che compaiono solo negli avvisi (es. senza SOA e con lavori solo nel 2026): nome, regioni, categorie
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
            app = bool(ORD.search(testo) or (AQ.search(testo) and LEGATO.search(testo)))
            tipo = "app" if app else "aq" if AQ.search(testo) else "rti" if len(soggetti) > 1 else ""
            base, off = it.get("valore") or 0, it.get("vincente") or 0
            val = off if off > 0 and (base <= 0 or off <= base * 1.5) else base
            nomi = {re.sub(r"^IT", "", (x.get("cf") or "").strip().upper()): x.get("nome") for x in it.get("aggiudicatari") or []}
            for cf in soggetti:
                cf = re.sub(r"^IT", "", cf.strip().upper())
                if cf not in d["imprese"] and re.fullmatch(r"\d{11}", cf):
                    n = nuove.setdefault(cf, {"nome": nomi.get(cf) or "", "reg": Counter(), "cat": Counter()})
                    r_ = g._COMUNI.get(g._norm(it.get("istat") or "")) if it.get("istat") else None
                    if r_:
                        n["reg"][r_] += 1
                    for c in it.get("cat") or []:
                        n["cat"][re.sub(r"\s+", "", c.upper())] += 1
                    d["imprese"][cf] = {"nome": n["nome"], "prov": None, "reg": None, "soa": [], "_nuova": True}
                if cf in d["imprese"]:
                    i = val if val <= 3e9 and (tipo in ("rti", "aq") or val <= max(cap(d["imprese"][cf]) * 10, 20e6)) else 0
                    dd = (a.get("pubblicato") or "")[:10]
                    pvl.setdefault(cf, {})[it["cig"]] = {"d": dd if dd <= oggi else None, "e": (a.get("ente") or "")[:60],
                        "o": (it.get("descr") or a.get("titolo") or "")[:110], "i": round(i), "r": 0, "t": tipo, "fonte": "pvl"}
aggiunti = 0
for cf, x in d["imprese"].items():
    v = x.get("vinte")
    gia = set((v or {}).pop("cig", []) or [])
    visti = {chiave(u) for u in (v or {}).get("ultime") or [] if u and chiave(u)}
    nuovi = []
    for c, r in sorted((pvl.get(cf) or {}).items(), key=lambda kv: kv[1]["d"] or "", reverse=True):
        k = chiave(r)
        if c in gia or (k and k in visti):
            continue
        if k:
            visti.add(k)
        nuovi.append(r)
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
for cf, n in nuove.items():
    x = d["imprese"].get(cf)
    if x and x.pop("_nuova", None):
        x["reg"] = n["reg"].most_common(1)[0][0] if n["reg"] else None
        x["cat_v"] = [[c, k] for c, k in n["cat"].most_common(6)]
for cf in [cf for cf, x in d["imprese"].items() if x.get("_nuova")]:
    d["imprese"][cf].pop("_nuova", None)
print("imprese senza SOA:", sum(1 for x in d["imprese"].values() if not x.get("soa")), "· solo dagli avvisi:", len(nuove))
anno = (ultimo or "")[:4]
for cf, x in d["imprese"].items():
    v = x.get("vinte")
    if v:
        v.pop("cig", None)
        v["anno"] = sum(1 for r in (pvl.get(cf) or {}).values() if (r["d"] or "").startswith(anno) and r["t"] != "app")
        v["ultime"] = [u for u in v.get("ultime") or [] if u]
print("contratti aggiunti dalla Pubblicità legale:", aggiunti, "· archivio fino al", ultimo)
gruppi = {}
for cf, x in d["imprese"].items():
    gruppi.setdefault(cf[:3], {})[cf] = x
for k, v in gruppi.items():
    json.dump({"generato": d["generato"], "imprese": v}, open(f"g/imp/{k}.json", "w"), ensure_ascii=False, separators=(",", ":"))
print("file", len(gruppi), "imprese", len(d["imprese"]))

# ---- anagrafe per tutte le altre partite IVA (chi ha partecipato a gare pubbliche o ha avuto una SOA): g/anag/<prime 3 cifre>.json
#      {piva: [nome, regione, gare a cui ha partecipato, di cui di lavori]}
if os.path.exists("indici/anagrafe.json.gz"):
    an = json.load(gzip.open("indici/anagrafe.json.gz", "rt"))["imprese"]
    shutil.rmtree("g/anag", ignore_errors=True)
    os.makedirs("g/anag", exist_ok=True)
    gr = {}
    for cf, r_ in an.items():
        nome, prov, n_tutte, n_lav = r_[:4]
        cats = r_[4] if len(r_) > 4 else []
        if cf in d["imprese"] or not nome:
            continue
        reg = g._COMUNI.get(g._norm(prov or "")) if prov else None
        gr.setdefault(cf[:3], {})[cf] = [nome, reg, n_tutte, n_lav] + ([cats] if cats else [])
    for k, v in gr.items():
        json.dump(v, open(f"g/anag/{k}.json", "w"), ensure_ascii=False, separators=(",", ":"))
    print("anagrafe per il sito:", sum(len(v) for v in gr.values()), "società in", len(gr), "file")

