"""Diagnosi sul server italiano: il lettore su un campione di gare perse."""
import subprocess, sys, time
PROVE = [('BD8DA3DE19', 'https://www.polimi.it/imprese/bandi-per-le-imprese/bandi-di-gara'), ('BD9418376F', 'https://sestrilevante.trasparenza-valutazione-merito.it/web/trasparenza/papca-g/-/papca/display/3214513'), ('BD95676121', 'https://bitonto.trasparenza-valutazione-merito.it/web/trasparenza/papca-g/-/papca/display/10603105'), ('BD924DD33B', 'https://casaspa.acquistitelematici.it/tender/1000'), ('BD98FD6A0A', 'https://www.comune.verona.it/Amministrazione-Trasparente/Bandi-di-gara-e-contratti'), ('BD71E528EF', 'https://www.agisupply.it/esop/guest/go/opportunity/detail?opportunityId=26097'), ('BDA1C220DF', 'https://vigevano.e-pal.it/L190/?idSezione=&activePage=&search='), ('BDB85EF223', 'https://pgt.regione.campania.it/portalegare/'), ('BDC118204B', 'https://comunecelle.tuttogare.it/gare/dettaglio.php?codice=1776'), ('BDBDBC46D3', 'https://acquisti.stradeanas.it/esop/guest/go/opportunity/detail?opportunityId=26044'), ('BDCA5F83D5', 'https://www.comune.vezza-d-oglio.bs.it/'), ('BDDB5B0E8C', 'https://anbilazio.acquistitelematici.it/tender/8529')]
for cig, url in PROVE:
    t = time.time()
    try:
        p = subprocess.run([sys.executable, "/opt/garapronta/documenti.py", "--una", url, f"/tmp/dg/{cig}", cig, ""], capture_output=True, text=True, timeout=420)
        out = p.stdout.strip()[-200:]
    except Exception as e:
        out = repr(e)
    print(f"== {round(time.time() - t):4}s {out} {url[:100]}", flush=True)
