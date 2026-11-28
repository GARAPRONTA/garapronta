"""Diagnosi sul server italiano: Sintel per CIG, Roma SUAFF (JSON e download), SITAT (risposte REST)."""
import sys, time, json
sys.path.insert(0, "/opt/garapronta")
import documenti
from playwright.sync_api import sync_playwright
for cig in "BDE68A9FEE,BDCD058BE0,BCEC107BE9".split(","):
    t = time.time()
    f = documenti.browser_sintel(cig)
    print(f"== Sintel {cig} {round(time.time()-t)}s {len(f)} file {[n for n, _ in f][:5]}", flush=True)
st, h, body, _ = documenti._get("https://www.comune.roma.it/SUAFF-public/suaff-npa-public/trasparenza/61205/repositorydoc?sezione=Pubblicazione&page=0&size=3", headers={"accept": "application/json"})
print("== Roma JSON", st, body[:1500].decode("utf-8", "ignore"), flush=True)
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(user_agent=documenti.UA, locale="it-IT", accept_downloads=True)
    pg = ctx.new_page()
    pg.goto("https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/61205", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(12000)
    try:
        with pg.expect_download(timeout=20000) as dl:
            pg.get_by_text("norme-tecniche.pdf").first.click(timeout=5000)
        print("   download:", dl.value.url, dl.value.suggested_filename)
    except Exception as e:
        print("   click errore", repr(e)[:200])
    corpi = []
    pg2 = ctx.new_page()
    def r(resp):
        if "sitat-app/rest" in resp.url:
            try:
                corpi.append((resp.status, resp.url, resp.text()[:1500]))
            except Exception as e:
                corpi.append((resp.status, resp.url, repr(e)))
    pg2.on("response", r)
    pg2.goto("https://webs.rete.toscana.it/sitat/trasparenza/#/procedura?uuid=START_deef66da-0a58-4431-cc25-d7e071c71391", wait_until="domcontentloaded", timeout=60000)
    pg2.wait_for_timeout(15000)
    for c in corpi:
        print("== SITAT", c)
    print("   testo:", (pg2.inner_text("body") or "")[:1200].replace("\n", " | "))
    b.close()
