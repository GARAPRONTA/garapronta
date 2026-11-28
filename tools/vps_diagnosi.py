"""Diagnosi sul server italiano: come si scarica un documento dalla trasparenza del Comune di Roma (SUAFF)."""
import sys
sys.path.insert(0, "/opt/garapronta")
import documenti
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(user_agent=documenti.UA, locale="it-IT", accept_downloads=True)
    pg = ctx.new_page()
    rich = []
    ctx.on("request", lambda r: rich.append(f"{r.method} {r.url[:200]}"))
    pg.goto("https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/61205", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(12000)
    els = pg.locator("a, button, span, td, li").filter(has_text=documenti.EST_RE)
    print("voci con nome di file:", els.count())
    for i in range(min(els.count(), 3)):
        print("  voce:", els.nth(i).inner_text()[:80], "| tag:", els.nth(i).evaluate("e => e.outerHTML.slice(0,300)"))
    n0 = len(rich)
    try:
        with pg.expect_download(timeout=15000) as dl:
            els.first.click(timeout=4000)
        print("download:", dl.value.url, dl.value.suggested_filename)
    except Exception as e:
        print("niente download:", repr(e)[:120])
    pg.wait_for_timeout(3000)
    print("pagine aperte:", [x.url[:150] for x in ctx.pages])
    print("richieste dopo il clic:", [x for x in rich[n0:] if "comune.roma" in x][:15])
    b.close()
