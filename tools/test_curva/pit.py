"""Verifica sullo storico della curva 'a questo ribasso vinci X volte su 100' (parte senza soglia di esclusione).
Per ogni gara del secondo semestre 2025 al prezzo più basso si prendono le gare gemelle aggiudicate PRIMA della sua
pubblicazione (pipeline/ribassi.stima con oggi = data di pubblicazione) e si guarda dove cade il ribasso vincente vero
nella distribuzione pesata delle gemelle (PIT). Se la curva è giusta, il ribasso vero cade sotto il livello X% delle
gemelle X volte su 100."""
import sys, os, json, random, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "pipeline"))
os.chdir(os.path.join(os.path.dirname(__file__), "..", ".."))
import ribassi as rb
_o = rb.posizione
rb.posizione = lambda i, c, p, r: _o(c, "", p, r) if str(c).isdigit() else _o(i, c, p, r)
import csv, gzip
R = rb.carica()
righe = []
for x in csv.DictReader(gzip.open("indici/esiti_lavori.csv.gz", "rt", encoding="utf-8"), delimiter=";"):
    dp = rb._data(x.get("data_pub"))
    if not dp or not ("2025-07-01" <= dp.isoformat() <= "2025-12-31"):
        continue
    if rb._crit(x["criterio"]) != "prezzo" or rb._proc(x["procedura"]) not in ("aperta", "negoziata"):
        continue
    try:
        rib, imp = float(x["rib"]), float(x["importo"])
        n = int(float(x.get("offerte") or 0))
    except ValueError:
        continue
    if not (0.01 <= rib < 60) or imp < 40000:
        continue
    righe.append((x, dp, rib, imp, n))
random.seed(7)
random.shuffle(righe)
righe = righe[:int(sys.argv[1]) if len(sys.argv) > 1 else 1200]
out = []
for x, dp, rib, imp, n in righe:
    s = rb.stima(x["cf"], x["provincia"], x["regione"], x["cat"], imp, "prezzo", rb._proc(x["procedura"]), x["oggetto"],
                 x.get("cod_cpv") or "", oggi=dp, comune=str(x.get("luogo_istat") or "").split(".")[0])
    if not s:
        continue
    d = s["_distrib"]
    tot = sum(w for _, w, _ in d)
    sotto = sum(w for r, w, _ in d if r < rib) / tot
    pari = sum(w for r, w, _ in d if r == rib) / tot
    out.append({"cig": x["cig"], "proc": rb._proc(x["procedura"]), "n": n, "rib": rib, "pit": sotto + random.random() * pari,
                "med": s["med"], "lo80": s.get("lo80"), "hi80": s.get("hi80"), "reg": x["regione"],
                "d": [(r, round(w / tot, 5), nn) for r, w, nn in d]})
json.dump(out, open("tools/test_curva/pit.json", "w"))
print(len(out))
