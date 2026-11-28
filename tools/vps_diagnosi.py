"""Diagnosi sul server italiano: JAGGAER con attese diverse, Sintel ricerca, SITAT, Roma SUAFF."""
import sys, time, json
sys.path.insert(0, "/opt/garapronta")
import documenti
from playwright.sync_api import sync_playwright
UA = documenti.UA
def apri(url, wait, accept=True, attesa=60):
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=UA, locale="it-IT", accept_downloads=accept)
        pg = ctx.new_page()
        rete = []
        pg.on("response", lambda r: rete.append(f"{r.status} {r.request.method} {r.url[:160]}"))
        t = time.time()
        try:
            pg.goto(url, wait_until=wait, timeout=60000)
        except Exception as e:
            print("   goto:", repr(e)[:150])
        for i in range(attesa // 5):
            pg.wait_for_timeout(5000)
            if pg.locator("a").count() > 15:
                break
        print(f"   [{wait} accept={accept}] {round(time.time()-t)}s {pg.url[:110]} link={pg.locator('a').count()}")
        return pg, ctx, b, rete
for wait, acc in [("commit", False), ("commit", True), ("load", True)]:
    pg, ctx, b, rete = apri("https://acquisti.stradeanas.it/esop/guest/go/opportunity/detail?opportunityId=26304", wait, acc)
    if wait == "commit" and not acc:
        print("   rete:", [x for x in rete if "stradeanas" in x][:12])
    b.close()
print("== Sintel ricerca")
pg, ctx, b, rete = apri("https://www.sintel.regione.lombardia.it/eprocdata/sintelSearch.xhtml", "domcontentloaded")
print("   input:", pg.eval_on_selector_all("input,select", "els => els.map(e => [e.tagName, e.type, e.name, e.id, e.placeholder].join('|'))")[:30])
try:
    pg.get_by_role("button", name="Applica").first.click(timeout=3000); pg.wait_for_timeout(6000)
except Exception as e:
    print("   applica:", repr(e)[:100])
det = pg.eval_on_selector_all("a[href*=auctionDetail]", "els => els.map(e => [e.innerText.trim().slice(0,80), e.getAttribute('href')])")
print("   auctionDetail:", len(det), det[:5])
print("   testo:", (pg.inner_text("body") or "")[2000:3500].replace("\n", " | "))
b.close()
for u in ["https://webs.rete.toscana.it/sitat-app/rest/gestione-trasparenza-ms/v1/public/procedura?uuid=START_deef66da-0a58-4431-cc25-d7e071c71391"]:
    st, h, body, _ = documenti._get(u, headers={"accept": "application/json"})
    print("== SITAT", st, body[:1500])
print("== Roma SUAFF")
pg, ctx, b, rete = apri("https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/61205", "domcontentloaded", attesa=25)
print("   rete:", [x for x in rete if "SUAFF" in x or "api" in x.lower()][:15])
print("   testo:", (pg.inner_text("body") or "")[:800].replace("\n", " | "))
b.close()
