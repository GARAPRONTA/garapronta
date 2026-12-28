"""Il verdetto dell'email (Python) e quello della scheda (JavaScript) devono dire sempre la stessa cosa: prova su tutte le gare degli abbonati."""
import datetime, glob, gzip, json, sys
from collections import Counter
sys.path[:0] = ["pipeline", "tools"]
import garapronta as g
import pag_letto as PL
from playwright.sync_api import sync_playwright

PL.reso("x"); g.RESOCONTI = PL._R          # le schede lette per intero correggono categorie e importi

PROFILI = ["OG1-V, OG3-VIII, OG6-III, OG8-III, OS1-I, OS12-B-III-BIS, OS18-A-III-BIS, OS21-VI, OS23-II, OS27-I, OS29-II", "OG1-II, OG3-I", "OG1-IV, OG3-II", "OG11-III, OS30-II, OS28-II", "OG2-IV, OG1"]
gare = json.load(open("abbonati/gare.json"))["gare"]
C, diversi, esempi = Counter(), [], {}
oggi = datetime.date.today().isoformat()
with sync_playwright() as p:
    pg = p.chromium.launch().new_page()
    for cig, x in gare.items():
        A = json.load(gzip.open(f"data/{x['giorno']}.json.gz"))
        a, it = next(((a, i) for a in A for i in a.get("items") or [] if i.get("cig") == cig), (None, None))
        if not it:
            continue
        g.completa_categorie(it); rq = g.requisiti_gara(it)
        h = g.blocco_partecipa(a, it, rq)
        if not h:
            C["senza categorie"] += 1; continue
        D = g.dati_verdetto(a, it, rq, g.categorie_partecipa(it, rq)[0])
        for n, soa in enumerate(PROFILI):
            cats, cl = g.leggi_soa(soa)
            S = {c.replace(" ", ""): {k.replace(" ", ""): v for k, v in cl.items()}.get(c.replace(" ", "")) for c in cats}
            py = g.verdetto(D, S, oggi)[1]
            pg.set_content(h); pg.evaluate("t=>gpSoa(t)", soa)
            t = pg.evaluate("document.getElementById('sem').innerText"); js = t.split("\n")[0].replace("● ", "")
            if py != js:
                diversi.append((cig, soa, py, js))
            if n == 0:
                C[js] += 1; esempi.setdefault(js, []).append((cig, t))
print(dict(C)); print("diversi:", len(diversi), diversi[:5])
for k, v in esempi.items():
    print("##", k); [print("  ", c, " / ".join(t.split("\n")[2:])[:420]) for c, t in v[:2]]
sys.exit(bool(diversi))
