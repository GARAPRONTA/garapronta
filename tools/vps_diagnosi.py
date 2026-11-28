"""Diagnosi sul server italiano: Sintel ricerca, SITAT, Roma SUAFF."""
import sys, time
sys.path.insert(0, "/opt/garapronta")
import documenti
from playwright.sync_api import sync_playwright

def apri(url, fn, attesa=40):
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=documenti.UA, locale="it-IT", accept_downloads=True)
        pg = ctx.new_page()
        rete = []
        pg.on("response", lambda r: rete.append(f"{r.status} {r.request.method} {r.url[:170]}"))
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            print("   goto:", repr(e)[:150])
        for i in range(attesa // 5):
            pg.wait_for_timeout(5000)
            if pg.locator("a").count() > 15:
                break
        try:
            fn(pg, rete)
        except Exception as e:
            print("   errore:", repr(e)[:300])
        b.close()

def sintel(pg, rete):
    print("   input:", pg.eval_on_selector_all("input,select", "els => els.map(e => [e.tagName, e.type, e.name, e.id, e.placeholder].join('|'))")[:30])
    try:
        pg.get_by_role("button", name="Applica").first.click(timeout=3000)
        pg.wait_for_timeout(8000)
    except Exception as e:
        print("   applica:", repr(e)[:100])
    det = pg.eval_on_selector_all("a[href*=auctionDetail]", "els => els.map(e => [e.innerText.trim().slice(0,80), e.getAttribute('href')])")
    print("   auctionDetail:", len(det), det[:5])
    print("   testo:", (pg.inner_text("body") or "")[1500:3000].replace("\n", " | "))
    print("   rete:", [x for x in rete if "sintel" in x and "xhtml" in x][-8:])

def roma(pg, rete):
    print("   rete:", [x for x in rete if "comune.roma" in x and not x.split()[-1].endswith((".js", ".css", ".png", ".svg", ".woff2"))][:20])
    print("   testo:", (pg.inner_text("body") or "")[:900].replace("\n", " | "))

print("== Sintel ricerca", flush=True)
apri("https://www.sintel.regione.lombardia.it/eprocdata/sintelSearch.xhtml", sintel)
st, h, body, _ = documenti._get("https://webs.rete.toscana.it/sitat-app/rest/gestione-trasparenza-ms/v1/public/procedura?uuid=START_deef66da-0a58-4431-cc25-d7e071c71391", headers={"accept": "application/json"})
print("== SITAT", st, body[:2000], flush=True)
print("== Roma SUAFF", flush=True)
apri("https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/61205", roma, attesa=25)
