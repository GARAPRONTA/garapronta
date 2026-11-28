"""Diagnosi sul server italiano: browser_scarica su JAGGAER (Anas, FVG) e Maggioli (Bari)."""
import sys, time
sys.path.insert(0, "/opt/garapronta")
import documenti
for url in ["https://acquisti.stradeanas.it/esop/guest/go/opportunity/detail?opportunityId=26304",
            "https://eappalti.regione.fvg.it/esop/guest/go/opportunity/detail?opportunityId=26006",
            "https://portaleappalti.comune.bari.it/PortaleAppalti/it/procedure/codice/L26013"]:
    t = time.time()
    l, f = documenti.browser_scarica(url)
    print(f"== {round(time.time() - t)}s {url}\n   {len(l)} link, {len(f)} file: {[n for n, _ in f][:6]}", flush=True)
