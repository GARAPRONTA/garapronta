"""Scrive docs/progetto/09_COPERTURA.md: quante gare di lavori hanno i documenti letti, per piattaforma, ultimi 30 giorni."""
import glob, json, os
from collections import Counter, defaultdict
from datetime import datetime, timedelta

limite = (datetime.now() - timedelta(days=31)).strftime("%Y/%m/%d")
tot, per, persi = Counter(), defaultdict(Counter), []
giorni = 0
for f in sorted(glob.glob("testi/*/*/*/rapporto.json")):
    g = "/".join(f.split("/")[1:4])
    if g < limite:
        continue
    giorni += 1
    for r in json.load(open(f)):
        e = r["esito"].split(" (")[0]
        tot[e] += 1
        per[r.get("piattaforma") or "?"][e] += 1
        if e != "ok":
            persi.append((g, r["cig"], r.get("piattaforma") or "?", r["esito"], r["url"]))
n = sum(tot.values())
ris = tot["documenti riservati agli invitati"]
righe = [f"# Copertura documenti di gara (aggiornata da sola ogni mattina)", "",
         f"Ultimo aggiornamento: {datetime.now():%d/%m/%Y %H:%M} · {giorni} giorni · {n} gare di lavori (bandi e indagini).", "",
         f"- **Lette con i documenti: {tot['ok']} su {n} ({tot['ok'] / max(1, n):.0%})**",
         f"- Sulle gare con documenti pubblici (escluse {ris} a inviti): **{tot['ok'] / max(1, n - ris):.0%}**", "",
         "## Esiti", "", "| Esito | Gare |", "|---|---|"]
righe += [f"| {e} | {c} |" for e, c in tot.most_common()]
def perche(e, u):
    import re
    from urllib.parse import urlparse
    if e.startswith("documenti riservati"):
        return "gara a inviti (documenti solo agli invitati)"
    if re.search(r"traspare\.com|acquistinretepa|/esop/", u):
        return "piattaforma che blocca i programmi (Traspare, MEPA, JAGGAER)"
    if e.startswith("sito non raggiungibile") or e.startswith("sito con certificato") or "non raggiungibile ora" in e:
        return "sito dell'ente momentaneamente giù o con certificato scaduto (riprovato)"
    if re.search(r"esiti|esito", u, re.I):
        return "gara già chiusa: l'ente ha tolto i documenti"
    pth = urlparse(u).path.strip("/")
    if not re.search(r"\d", u.split("//", 1)[-1].split("/", 1)[-1]) or re.search(r"sintelSearch|Home\.aspx|/wps/portal", u):
        return "l'ente ha dato un link generico (home o sezione), non la gara"
    return "da sistemare (lettore o sito)"
motivi = Counter(perche(e, u) for g, cig, p, e, u in persi)
righe += ["", "## Perché mancano", "", "| Motivo | Gare |", "|---|---|"]
righe += [f"| {m} | {c} |" for m, c in motivi.most_common()]
righe += ["", "## Piattaforme con più gare perse", "", "| Piattaforma | Lette | Perse | Motivi |", "|---|---|---|---|"]
for p, c in sorted(per.items(), key=lambda x: -(sum(x[1].values()) - x[1]["ok"]))[:30]:
    perse = sum(c.values()) - c["ok"]
    if perse:
        motivi = ", ".join(f"{e} {k}" for e, k in c.most_common() if e != "ok")
        righe.append(f"| {p} | {c['ok']} | {perse} | {motivi} |")
righe += ["", "## Ultime gare perse (più recenti prima)", "", "| Giorno | CIG | Piattaforma | Esito | Link |", "|---|---|---|---|---|"]
for g, cig, p, e, u in sorted(persi, reverse=True)[:80]:
    righe.append(f"| {g} | {cig} | {p} | {e} | {u[:90]} |")
os.makedirs("docs/progetto", exist_ok=True)
open("docs/progetto/09_COPERTURA.md", "w").write("\n".join(righe) + "\n")
print("\n".join(righe[:8]))

# --- log del servizio dal vivo: la copertura delle gare di IERI (lette il giorno stesso), che è il numero per le imprese
import csv
from datetime import datetime as _dt, timedelta as _td
ieri = (_dt.now() - _td(days=1)).strftime("%Y/%m/%d")
fy = f"testi/{ieri}/rapporto.json"
if os.path.exists(fy):
    rr = json.load(open(fy))
    nn = len(rr)
    ok = sum(1 for r in rr if r["esito"] == "ok")
    ris = sum(1 for r in rr if r["esito"].startswith("documenti riservati"))
    pubbliche = max(1, nn - ris)
    riga = {"giorno": ieri, "gare": nn, "lette": ok, "a_inviti": ris,
            "pct_tutte": round(ok / max(1, nn) * 100), "pct_pubbliche": round(ok / pubbliche * 100)}
    log = "docs/progetto/copertura_giornaliera.csv"
    righe_log = []
    if os.path.exists(log):
        righe_log = [r for r in csv.DictReader(open(log)) if r["giorno"] != ieri]
    righe_log.append(riga)
    righe_log.sort(key=lambda r: r["giorno"])
    with open(log, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["giorno", "gare", "lette", "a_inviti", "pct_tutte", "pct_pubbliche"])
        w.writeheader()
        w.writerows(righe_log)
    print(f"servizio dal vivo ({ieri}): {ok}/{nn} = {riga['pct_tutte']}% (pubbliche {riga['pct_pubbliche']}%)")
