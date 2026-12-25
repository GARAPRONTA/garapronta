import re, sys, time, json, urllib.request, urllib.parse
sys.path[:0] = ["tools"]
from inviti_live import CTX, UA
def get(u):
    time.sleep(5.2)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=25, context=CTX); return r.status, r.read().decode("utf-8", "replace")
    except Exception as e: return repr(e)[:100], ""
for h in ["comunelaquila.tuttogare.it", "apmgroup.tuttogare.it", "piattaforma.asmecomm.it"]:
    c, t = get(f"https://{h}/index.php"); print("\n#####", h, c, sorted(set(re.findall(r'href="(/[a-z_]+/(?:index\.php)?)["?]', t))))
    q = {"draw": 1, "start": 0, "length": 25, "stato": "", "tipologia": "", "criterio": "", "procedura": "", "ente": "", "somma_urgenza": 0, "finanza_progetto": 0, "pari_opportunita": 0}
    c, x = get(f"https://{h}/gare/table.php?" + urllib.parse.urlencode(q)); print("gare", c, x[:200])
    try:
        for r in json.loads(x)["data"]: print("  ", [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(v)))[:110] for v in r])
    except Exception as e: print(e)
    for p in ["archivio_professionisti", "archivio_albo", "archivio_indagini", "archivio_avvisi", "avvisi", "archivio_manifestazioni", "manifestazioni", "concorsi"]:
        c, t = get(f"https://{h}/{p}/index.php"); print("--", p, c, len(t), re.findall(r"(?:url|ajax|sAjaxSource)[\"']?\s*:\s*[\"']([^\"']+)", t)[:4], re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", (re.search(r"(?is)<h1.*?</h1>", t) or [""])[0]))[:80])
        if c == 200:
            for m in re.findall(r"(?is)\$\([^)]*\)\.(?:DataTable|dataTable)\(.{0,900}", t)[:1]: print(re.sub(r"\s+", " ", m)[:700])
            c, y = get(f"https://{h}/{p}/table.php?draw=1&start=0&length=20"); print("   table:", c, re.sub(r"\s+", " ", y)[:900])
