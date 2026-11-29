"""Diagnosi sul server italiano: ricerca Sintel per CIG, cosa mostra la pagina."""
import sys
sys.path.insert(0, "/opt/garapronta")
import documenti
from playwright.sync_api import sync_playwright
for cig in ['BCEC107BE9', 'BDF0795571', 'BDEB96D651']:
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_context(user_agent=documenti.UA, locale="it-IT").new_page()
        pg.goto("https://www.sintel.regione.lombardia.it/eprocdata/sintelSearch.xhtml", wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(5000)
        print("==", cig)
        print("   select:", pg.eval_on_selector_all("select", "els => els.map(e => [e.id, Array.from(e.options).map(o => o.text).join('/')].join(': '))"))
        print("   checkbox:", pg.eval_on_selector_all("input[type=checkbox], input[type=radio]", "els => els.map(e => [e.id, e.checked, (e.labels && e.labels[0] ? e.labels[0].innerText : '')].join('|'))")[:30])
        pg.locator("input[id$=cigCodeArca]").first.fill(cig)
        pg.get_by_role("button", name="Applica").first.click()
        pg.wait_for_timeout(8000)
        t = pg.inner_text("body") or ""
        i = t.find("Risultat")
        print("   risultati:", pg.locator("a[href*=auctionDetail]").count(), "|", t[max(0, i - 200): i + 700].replace("\n", " | "))
        b.close()
