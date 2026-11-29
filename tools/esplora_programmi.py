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


# giro 2: app pubblica "pubblicazioni" del Servizio Contratti Pubblici e catalogo ANAC
def esplora_app(u):
    t = prova(u, mostra=200)
    if not t:
        return
    for js in re.findall(r'''src=["']([^"']+\.js)["']''', t)[:10]:
        ju = urllib.parse.urljoin(u, js)
        try:
            _, _, b = get(ju, 8_000_000)
            s = b.decode("utf-8", "replace")
        except Exception as ex:
            log("   JS errore", ju, ex)
            continue
        log(f"   JS {ju} ({len(s)} caratteri)")
        for x in sorted(set(re.findall(r'''["'`]((?:https?://|/)[^"'`\s]{3,140})["'`]''', s))):
            if re.search(r"ws|api|rest|programm|pubblic|ricerca|intervent|open|scheda|export|csv|json", x, re.I):
                log("      PATH", x)
        for m in list(re.finditer(r"captcha", s, re.I))[:6]:
            log("      CAPTCHA ...", s[max(0, m.start() - 160):m.end() + 160].replace("\n", " "))


# giro 3: pagina pubblica di consultazione e app collegate
t = prova("https://www.serviziocontrattipubblici.it/it/consultazione/programmazione-lavori-beni-e-servizi/", n=2_000_000, mostra=0)
viste = set()
if t:
    tt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    log("   TESTO", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", tt))[:2500])
    for l in sorted(set(re.findall(r'''(?:href|src)=["']([^"']+)["']''', t))):
        log("   LINK", l)
        if re.search(r"programm|pubblicaz|ricerca|consult|open|csv|json", l, re.I) and not re.search(r"\.(css|png|jpg|svg|ico|woff)", l, re.I):
            u = urllib.parse.urljoin("https://www.serviziocontrattipubblici.it/it/consultazione/programmazione-lavori-beni-e-servizi/", l)
            if u not in viste and len(viste) < 6 and "serviziocontrattipubblici" in u:
                viste.add(u)
                esplora_app(u)
for u in ("https://www.serviziocontrattipubblici.it/pubblicazioni-fe/", "https://www.serviziocontrattipubblici.it/scppubblicazioni-fe/",
          "https://www.serviziocontrattipubblici.it/pubblicazioni/index.html"):
    if u not in viste:
        esplora_app(u)
for u in ("https://dati.mit.gov.it/scp/v_od_esiti.csv", "https://dati.mit.gov.it/"):
    prova(u, n=1500, mostra=300)

open(f"docs/diag/programmi_{DOVE}.txt", "w").write("\n".join(out))
