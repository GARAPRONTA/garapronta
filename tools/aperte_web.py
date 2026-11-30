"""Gare di lavori ancora aperte (bandi e indagini di mercato con scadenza futura), per regione: g/aperte/<regione>.json.
Le legge l'anteprima "scrivi la tua partita IVA" della home. Gira ogni giorno dopo gli avvisi."""
import glob, gzip, json, os, re, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "pipeline")
import garapronta as g

ora = datetime.now(timezone.utc)
lim = (ora - timedelta(days=120)).strftime("%Y/%m/%d")
per_reg, visti = {}, set()
for f in sorted(glob.glob("data/20*/*/*.json.gz")):
    if f[5:15] < lim:
        continue
    for a in json.load(gzip.open(f, "rt")):
        if a.get("tipo") != "avviso" or a.get("tipologia") not in ("BANDI", "INDAGINI_DI_MERCATO_SOTTO_SOGLIA"):
            continue
        for it in a.get("items") or []:
            if (it.get("natura") or "").lower() not in ("lavori", "works") or not it.get("cig") or it["cig"] in visti:
                continue
            sc = it.get("scadenza") or a.get("scadenza")
            try:
                d = datetime.fromisoformat(sc.replace("Z", "+00:00"))
                d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if d < ora:
                continue
            reg = g.regione(it)
            if not reg:
                continue
            visti.add(it["cig"])
            per_reg.setdefault(reg, []).append({
                "cig": it["cig"], "t": (it.get("descr") or a.get("titolo") or "")[:160], "e": a.get("ente") or "",
                "v": round(it.get("valore") or 0), "s": d.strftime("%Y-%m-%d"),
                "c": [c.replace(" ", "") for c in it.get("cat") or []], "k": "indagine" if a["tipologia"].startswith("INDAGINI") else "bando",
                "u": f"g/{it['cig']}.html" if os.path.exists(f"g/{it['cig']}.html") else (a.get("link") or "")})
os.makedirs("g/aperte", exist_ok=True)
for reg, l in per_reg.items():
    l.sort(key=lambda x: x["s"])
    slug = re.sub(r"[^a-z]+", "-", reg.lower()).strip("-")
    json.dump({"regione": reg, "aggiornato": ora.strftime("%Y-%m-%d"), "gare": l}, open(f"g/aperte/{slug}.json", "w"),
              ensure_ascii=False, separators=(",", ":"))
print("gare aperte:", sum(len(l) for l in per_reg.values()), {k: len(v) for k, v in sorted(per_reg.items())})
