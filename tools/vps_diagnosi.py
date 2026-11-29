"""Diagnosi sul server italiano: capire le famiglie piu' numerose della coda lunga, tutte in un colpo."""
import sys, time, re, json, ssl, socket, urllib.request
sys.path.insert(0, "/opt/garapronta")
import documenti, lettori

def prova_get(url, nota=""):
    t = time.time()
    try:
        st, h, body, fu = documenti._get(url)
        print(f"   GET {st} {len(body)}B {round(time.time()-t,1)}s {h.get('content-type','')[:30]} -> {fu[:90]} {nota}")
        return st, body, fu
    except Exception as e:
        print(f"   GET errore {round(time.time()-t,1)}s: {type(e).__name__}: {str(e)[:120]} {nota}")
        return None, b"", url

print("### MAGGIOLI PortaleAppalti (URLError / lenta) — stesso software per tanti enti", flush=True)
for url in ["https://infogare.comune.brescia.it/PortaleAppalti/it/procedure/codice/G13053",
            "https://garetelematiche.provincia.terni.it/PortaleAppalti/it/procedure/codice/G04192",
            "https://appalti.erapmarche.it/PortaleAppalti/it/procedure/codice/G03009",
            "https://portaleappalti.gesap.it/PortaleAppalti/it/procedure/codice/G02728"]:
    print("==", url, flush=True)
    # 1) il certificato si verifica? che catena manda?
    host = re.sub(r"https://([^/]+)/.*", r"\1", url)
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=15) as s:
            with ctx.wrap_socket(s, server_hostname=host) as ss:
                print("   TLS ok (certificato verificato dal sistema)")
    except Exception as e:
        print("   TLS problema:", type(e).__name__, str(e)[:120])
    st, body, fu = prova_get(url)
    if st == 200 and b"scheda" not in body[:50].lower():
        links = lettori.link_file(body.decode("utf-8", "ignore"), fu)
        print("   link file diretti:", len(links), links[:3])

print("\n### JCityGov trasparenza-valutazione-merito (display -> ricerca)", flush=True)
for url in ["https://sestrilevante.trasparenza-valutazione-merito.it/web/trasparenza/papca-g/-/papca/display/3214513"]:
    print("==", url, flush=True)
    st, body, fu = prova_get(url)
    if st == 200:
        h = body.decode("utf-8", "ignore")
        print("   link_file:", lettori.link_file(h, fu)[:4])
        print("   base64 in pagina:", re.findall(r"atob\(\s*['\"]([A-Za-z0-9+/=]{20,})", h)[:3])
        print("   iframe/embed:", re.findall(r'(?:src|data)=["\']([^"\']+(?:pdf|download|allegat|documenti)[^"\']*)', h, re.I)[:5])

print("\n### SITAT Toscana (REST) — era 503", flush=True)
prova_get("https://webs.rete.toscana.it/sitat-app/rest/gestione-trasparenza-ms/v1/public/procedura?uuid=START_c02508c8-28be-43d1-142ca-352a188207f3")

print("\n### SardegnaCAT ctl_library (403)", flush=True)
prova_get("https://sardegnacat.regione.sardegna.it/application/ctl_library/document/document.asp?lo=base&JScript=BANDO_GARA_PORTALE&ID=1084883")

print("\n### Cineca amministrazionetrasparente (403)", flush=True)
prova_get("https://unipi.amministrazionetrasparente.cineca.it/archivio105_procedure-dal-01012024_0_5350320_566_1.html")
