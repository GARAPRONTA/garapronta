"""Diagnosi sul server italiano, passo passo: cosa trova il lettore diretto e il browser sulla coda lunga."""
import sys, time, json, re
sys.path.insert(0, "/opt/garapronta")
import documenti, lettori
from playwright.sync_api import sync_playwright
PROVE = [('BD9D09EF95', 'https://magenta.trasparenza-valutazione-merito.it/web/trasparenza/papca-g/-/papca/display/3199134'), ('BD97D19370', 'https://adespa.acquistitelematici.it/tender-esiti/dettaglio/697'), ('BD9032932E', 'https://app.albofornitori.it/alboeproc/albo_apsholding?customEntryView=elencoBandiAlboByLinkEntryView&idProcedura=943'), ('BDAC9769CB', 'https://cloudanac.cittametropolitana.na.it:9191/DettaglioGara.aspx?id=7793015b-39c2-4c25-95d8-6e782d77b39b'), ('BD98FD6A0A', 'https://www.comune.verona.it/Amministrazione-Trasparente/Bandi-di-gara-e-contratti'), ('BD92DA1F06', 'https://marinadigioiosaionica.tuttogare.it/gare/dettaglio.php?codice=42'), ('BD9C3E2D59', 'https://webs.rete.toscana.it/sitat/trasparenza/#/procedura?uuid=START_c02508c8-28be-43d1-142ca-352a188207f3')]
for cig, url in PROVE:
    print("==", cig, url, flush=True)
    try:
        st, h, body, fu = documenti._get(url)
        print("   diretto:", st, len(body), fu[:100], h.get("content-type"))
        if body[:4] != b"%PDF":
            l = lettori.link_file(body.decode("utf-8", "ignore"), fu)
            print("   link diretti:", len(l), l[:4])
    except Exception as e:
        print("   diretto errore:", repr(e)[:200])
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(user_agent=documenti.UA, locale="it-IT", accept_downloads=True)
            pg = ctx.new_page()
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(9000)
            html = pg.content()
            l = lettori.link_file(html, pg.url)
            print("   chrome:", pg.url[:100], "a:", pg.locator("a").count(), "link file:", len(l), l[:4])
            testo = (pg.inner_text("body") or "")
            print("   CIG nel testo:", cig in testo, "| testo:", testo[:500].replace("\n", " | "))
            altri = pg.eval_on_selector_all("a", "els => els.map(e => [e.innerText.trim().slice(0,60), (e.getAttribute('href')||'').slice(0,120), (e.getAttribute('onclick')||'').slice(0,80)]).filter(x => /allegat|document|scarica|download|pdf|p7m|zip|bando|disciplinare/i.test(x.join(' ')))")
            print("   ancore documento:", altri[:12])
            b.close()
    except Exception as e:
        print("   chrome errore:", repr(e)[:200])
