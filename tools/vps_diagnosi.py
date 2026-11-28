"""Diagnosi sul server italiano: browser_scarica su JAGGAER (Anas, FVG) e Maggioli (Bari)."""
import sys, time
sys.path.insert(0, "/opt/garapronta")
import documenti
for url in ["https://acquisti.stradeanas.it/esop/guest/go/opportunity/detail?opportunityId=26304",
            "https://eappalti.regione.fvg.it/esop/guest/go/opportunity/detail?opportunityId=26006",
            "https://portaleappalti.comune.bari.it/PortaleAppalti/it/procedure/codice/L26013"]:
    t = time.time()
    if "esop" in url:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(); ctx = b.new_context(user_agent=documenti.UA, locale="it-IT", accept_downloads=True); pg = ctx.new_page()
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            for i in range(12):
                pg.wait_for_timeout(5000)
                print("   ", i, pg.url[:100], pg.locator("a").count(), flush=True)
                if pg.locator("a").count() > 15:
                    break
            print("   testo:", (pg.inner_text("body") or "")[:400].replace("\n", " | "))
            b.close()
    l, f = documenti.browser_scarica(url)
    print(f"== {round(time.time() - t)}s {url}\n   {len(l)} link, {len(f)} file: {[n for n, _ in f][:6]}", flush=True)
