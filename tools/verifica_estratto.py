"""Controlla un estratto del lettore economico: ogni citazione deve esistere parola per parola nei documenti ORIGINALI della gara.
Uso: python3 tools/verifica_estratto.py CIG estratto.json"""
import glob, gzip, json, re, sys

cig, f = sys.argv[1], sys.argv[2]
orig = ""
for p in glob.glob(f"testi/2026/*/*/{cig}/*.json.gz"):
    orig += "\n".join(d.get("testo") or "" for d in json.load(gzip.open(p)))
norm = lambda s: re.sub(r"\s+", " ", re.sub(r"[‘’´`]", "'", re.sub(r"[“”«»]", '"', s))).strip().lower().replace(" -", "-").replace("- ", "-")
O = norm(orig)
E = json.load(open(f))
ok = ko = 0
scarti = []


def cit(campo, c):
    global ok, ko
    t = norm(c.get("testo") or "")
    if len(t) < 8:
        return
    if t in O:
        ok += 1
    else:
        ko += 1
        scarti.append((campo, c.get("testo", "")[:140]))


def giro(campo, v):
    if isinstance(v, dict):
        for c in v.get("citazioni") or []:
            cit(campo, c)
        for k, x in v.items():
            if k != "citazioni":
                giro(f"{campo}.{k}", x)
    elif isinstance(v, list):
        for x in v:
            giro(campo, x)


for k, v in E.items():
    giro(k, v)
print(f"{cig}: citazioni trovate parola per parola {ok}, NON trovate {ko}")
for c, t in scarti[:30]:
    print("  NON TROVATA", c, "::", t)
