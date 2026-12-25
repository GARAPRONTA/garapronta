"""Gare ancora aperte dei settori "Impianti e manutenzioni" e "Servizi tecnici", in tutta Italia.
  python tools/settori_aperte.py schede                     -> g/CIG.html per ognuna (quelle di lavori hanno già la loro scheda)
  python tools/settori_aperte.py prova "Settore" "Regioni"  -> anteprime/prova_<settore>.html: l'email che riceverebbe un iscritto (non spedisce nulla)
"""
import glob, gzip, json, os, re, sys
from collections import Counter
from datetime import datetime, timedelta
sys.path[:0] = ["pipeline", "tools"]
import garapronta as g, settori as S, pag_settori as P, abbonati as A


def aperte():
    out, da = {}, (A.ORA - timedelta(days=365)).strftime("%Y/%m/%d")
    for f in sorted(glob.glob("data/20*/*/*.json.gz")):
        if f[5:15] < da:
            continue
        for a in json.load(gzip.open(f, "rt")):
            if a.get("tipo") != "avviso" or a.get("tipologia") not in A.TIPI:
                continue
            for it in a.get("items") or []:
                d = S.di(a, it)
                if d and it.get("cig") and A.aperta(a, it, f[5:15]):
                    out[it["cig"]] = (f[5:15], a, it, d[0], d[1])
    return out


def per_utente(tutte, u):
    regs, vuole = set(g.regioni_di(u)), set(u.get("specialita") or [])
    return [(gi, a, it, sp) for gi, a, it, s, sp in tutte.values() if s == u["settore"] and (not regs or regs & set(S.regioni_di(a, it))) and (not vuole or vuole & set(sp))]


def schede(tutte=None):
    n, per = 0, Counter()
    os.makedirs("g", exist_ok=True)
    for cig, (gi, a, it, s, sp) in (tutte or aperte()).items():
        if (it.get("natura") or "").lower() == "lavori":
            continue
        rp = f"resoconti/{gi}.json"
        g.RESOCONTI = json.load(open(rp)) if os.path.exists(rp) else {}
        try:
            h = P.pagina(a, it, "indagine" if a["tipologia"].startswith("INDAGINI") else "bando")
        except Exception as ex:
            print("  scheda", cig, "errore:", repr(ex)[:200])
            continue
        open(f"g/{cig}.html", "w", encoding="utf-8").write(h)
        n += 1
        per[s] += 1
    print("Schede dei settori scritte:", n, dict(per))


def prova(settore, regione, giorno=None):
    u = {"settore": settore, "regione": regione, "specialita": [], "email": "prova"}
    giorno = giorno or g.giorno_default()
    d = datetime.strptime(giorno, "%d/%m/%Y")
    h, n = P.email(u, P.scegli(json.load(gzip.open(f"data/{d:%Y/%m/%d}.json.gz", "rt")), u), per_utente(aperte(), u), giorno)
    os.makedirs("anteprime", exist_ok=True)
    f = "anteprime/prova_" + re.sub(r"\W+", "_", settore.lower()) + ".html"
    open(f, "w", encoding="utf-8").write(h)
    print(f, n, "nuove", len(h))


if __name__ == "__main__":
    schede() if sys.argv[1:2] == ["schede"] else prova(*sys.argv[2:])
