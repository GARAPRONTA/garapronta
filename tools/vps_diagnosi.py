"""Diagnosi sul server italiano: browser_scarica passo per passo su JAGGAER (Anas) e Maggioli (Bari)."""
import sys, time, traceback
sys.path.insert(0, "/opt/garapronta")
import documenti, lettori
from playwright.sync_api import sync_playwright
for url in ["https://acquisti.stradeanas.it/esop/guest/go/opportunity/detail?opportunityId=26304", "https://eappalti.regione.fvg.it/esop/guest/go/opportunity/detail?opportunityId=26006",
            "https://portaleappalti.comune.bari.it/PortaleAppalti/it/procedure/codice/L26013"]:
    print("==", url, flush=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=documenti.UA, locale="it-IT", accept_downloads=True)
        pg = ctx.new_page()
        try:
            l, f = documenti.browser_scarica(url)
            print("   browser_scarica:", len(l), "link", len(f), "file", [n for n, _ in f][:6], flush=True)
            continue
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(8000)
            print("   pagina:", pg.url, "link:", pg.locator("a").count())
            documenti._cookie_e_sezione(pg)
            html = pg.content()
            links = lettori.link_file(html, pg.url)
            print("   link trovati:", len(links), links[:3])
            for u in links[:2]:
                try:
                    r = ctx.request.get(u, timeout=60000, headers={"referer": pg.url})
                    print("   request:", r.status, r.headers.get("content-type"), len(r.body()), r.body()[:60])
                except Exception as e:
                    print("   request errore:", repr(e)[:200])
                try:
                    with pg.expect_download(timeout=25000) as dl:
                        pg.evaluate("u => { const a = document.createElement('a'); a.href = u; document.body.appendChild(a); a.click(); }", u)
                    print("   download:", dl.value.suggested_filename)
                except Exception as e:
                    print("   download errore:", repr(e)[:200], "| pagina ora:", pg.url)
            t0 = time.time()
            l, f = documenti._scarica_pagina(pg, ctx, t0)
            print("   _scarica_pagina:", len(l), "link", len(f), "file", [n for n, _ in f][:5])
        except Exception:
            traceback.print_exc()
        b.close()
