"""Esplorazione delle fonti dei programmi triennali dei lavori (gira su GitHub e sul server italiano).
Scrive cosa trova in docs/diag/programmi_<dove>.txt. Solo letture pubbliche, user-agent dichiarato."""
import json
import re
import sys
import urllib.parse
import urllib.request

DOVE = sys.argv[1] if len(sys.argv) > 1 else "github"
UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) ricerca fonti open data"}
out = []


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    out.append(s)


def get(url, n=400_000, metodo="GET"):
    req = urllib.request.Request(url, headers=UA, method=metodo)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status, dict(r.headers), (r.read(n) if metodo == "GET" else b"")


def prova(url, n=400_000, mostra=600):
    try:
        st, h, b = get(url, n)
        t = b.decode("utf-8", "replace")
        log(f"\n== {url}\n   {st} {h.get('Content-Type')} len={h.get('Content-Length')}")
        log("   " + t[:mostra].replace("\n", "\n   "))
        return t
    except Exception as ex:
        log(f"\n== {url}\n   ERRORE {type(ex).__name__}: {str(ex)[:200]}")
        return None


# 1) catalogo open data MIT (CKAN)
for q in ("programmi", "programma triennale", "scp", "interventi", "opere"):
    t = prova(f"https://dati.mit.gov.it/catalog/api/3/action/package_search?q={urllib.parse.quote(q)}&rows=50", mostra=0) if True else None
    if t:
        try:
            j = json.loads(t)
            for p in j["result"]["results"]:
                log(f"   PKG {p['name']} | {p['title'][:90]}")
                for r in p.get("resources", []):
                    log(f"      RES {r.get('name','')[:60]} | {r.get('format')} | {r.get('url')}")
        except Exception as ex:
            log("   json?", ex)

# 2) cartella scp e nomi possibili
prova("https://dati.mit.gov.it/scp/", mostra=3000)
for nome in ("v_od_programmi", "v_od_programmi_lavori", "v_od_programma_lavori", "v_od_interventi", "v_od_interventi_lavori",
             "v_od_programmi_triennali", "v_od_avvisi", "v_od_bandi", "v_od_opere_incompiute", "v_od_esiti"):
    prova(f"https://dati.mit.gov.it/scp/{nome}.csv", n=3000, mostra=900)

# 3) pagine SCP
for u in ("https://www.serviziocontrattipubblici.it/it/open-data/",
          "https://www.serviziocontrattipubblici.it/scpprogrammi-fe/"):
    t = prova(u, mostra=300)
    if t:
        for l in sorted(set(re.findall(r'''(?:href|src)=["']([^"']+)["']''', t))):
            if re.search(r"csv|json|xml|open|programm|\.js|api|ws", l, re.I):
                log("   LINK", l)
        # API dentro i file js dell'app
        for js in re.findall(r'''src=["']([^"']+\.js)["']''', t)[:8]:
            ju = urllib.parse.urljoin(u, js)
            try:
                _, _, b = get(ju, 6_000_000)
                s = b.decode("utf-8", "replace")
                urls = sorted(set(re.findall(r'''["'](https?://[^"'\s]{8,120}|/[a-zA-Z0-9_\-]+(?:/[a-zA-Z0-9_\-{}.]+){1,6})["']''', s)))
                urls = [x for x in urls if re.search(r"ws|api|rest|programm|pubblic|ricerca|open", x, re.I)]
                log(f"   JS {ju} -> {len(urls)} percorsi")
                for x in urls[:120]:
                    log("      ", x)
            except Exception as ex:
                log("   JS errore", ju, ex)

# 4) ANAC open data (dal server italiano)
for q in ("programm", "programmazione", "interventi"):
    t = prova(f"https://dati.anticorruzione.it/opendata/api/3/action/package_search?q={q}&rows=50", mostra=0)
    if t:
        try:
            for p in json.loads(t)["result"]["results"]:
                log(f"   ANAC PKG {p['name']} | {p['title'][:90]}")
        except Exception as ex:
            log("   json?", ex)

open(f"docs/diag/programmi_{DOVE}.txt", "w").write("\n".join(out))
