"""Diagnosi sul server italiano: il lettore sulle gare difficili, con il tempo e l'esito."""
import json, subprocess, sys, time, gzip
PROVE = [('BD9032932E', 'https://app.albofornitori.it/alboeproc/albo_apsholding?customEntryView=elencoBandiAlboByLinkEntryView&idProcedura=943'), ('BD7CD0FBC5', 'https://eprocurement.gruppofs.it/esop/toolkit/negotiation/rfq/modify/configuration/initStepReadOnly.si?reset=true&isOnModification=false&_ncp=1792672144377.1581279-4'), ('BD8F1EB8A0', 'https://www.sintel.regione.lombardia.it/eprocdata/sintelSearch.xhtml'), ('BD70CECD5F', 'https://www.ariaspa.it'), ('BD9C3E2D59', 'https://webs.rete.toscana.it/sitat/trasparenza/#/procedura?uuid=START_c02508c8-28be-43d1-142ca-352a188207f3'), ('BD8728892D', 'https://acquisti.stradeanas.it/esop/guest/go/opportunity/detail?opportunityId=25946'), ('BD98FD6A0A', 'https://www.comune.verona.it/Amministrazione-Trasparente/Bandi-di-gara-e-contratti'), ('BD99F9ACA6', 'https://eappalti.regione.fvg.it/esop/guest/go/opportunity/detail?opportunityId=26006'), ('BDAC9769CB', 'https://cloudanac.cittametropolitana.na.it:9191/DettaglioGara.aspx?id=7793015b-39c2-4c25-95d8-6e782d77b39b'), ('BDA1C220DF', 'https://vigevano.e-pal.it/L190/?idSezione=&activePage=&search='), ('BDC9A0AB95', 'https://www.muzza.it/'), ('BDCA456AE1', 'https://www.fvgstrade.it/it/31063/avviso-ricerca-di-mercato-codice-mc26pvs001-interventi-di-manutenzione-straordinaria-per-il-ripristino-funzionale-dei-piani-viabili-lungo-tratte-di-piste-ciclabili-ciclopedonali-in-gestione-a-friuli-venezia-giulia-strade-s-p-a'), ('BDC7B818CB', 'https://portaleappalti.comune.bari.it/PortaleAppalti/it/procedure/codice/L26010'), ('BDD5E6DBD3', 'http://www.empulia.it/tno-a/empulia/SitePages/Home.aspx'), ('BDFCAFB4E7', 'https://cuc-comunitamontanativoli.org/PortaleAppalti/it/procedure/codice/G00267')]
for cig, url in PROVE:
    t = time.time()
    try:
        p = subprocess.run([sys.executable, "/opt/garapronta/documenti.py", "--una", url, f"/tmp/dg/{cig}", cig, ""],
                           capture_output=True, text=True, timeout=420)
        out, err = p.stdout.strip()[-300:], p.stderr.strip()[-600:]
    except Exception as e:
        out, err = "", repr(e)
    print(f"== {round(time.time() - t):4}s {out} {url[:90]}", flush=True)
    if err:
        print("   ERR", err)
