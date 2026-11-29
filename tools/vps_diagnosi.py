"""Diagnosi: come la pagina JCityGov carica i documenti, e la scheda Cineca."""
import sys, re, json
sys.path.insert(0, "/opt/garapronta")
import documenti, lettori

print("### JCityGov: codice della pagina display", flush=True)
url = "https://sestrilevante.trasparenza-valutazione-merito.it/web/trasparenza/papca-g/-/papca/display/3214513"
st, h, body, fu = documenti._get(url)
html = body.decode("utf-8", "ignore")
# cerco endpoint ajax, id risorsa, chiamate REST
for pat in [r'["\'](/[^"\']*(?:papca|allegat|download|documenti|resource)[^"\']*)["\']',
            r'data-[a-z-]*=["\']([^"\']+)["\']',
            r'(papca[A-Za-z]*\([^)]*\))',
            r'(/o/[^"\' ]+)',
            r'ajax[^;]{0,120}']:
    trovati = re.findall(pat, html, re.I)
    trovati = [t for t in trovati if not re.search(r'\.(css|js|png|svg|woff|jpg|gif)', str(t))]
    if trovati:
        print("  ", pat[:30], "->", list(dict.fromkeys(trovati))[:6])
# tabella allegati con id
for m in re.finditer(r'(allegat|download|documento)[^<>]{0,120}', html, re.I):
    print("   txt::", m.group(0)[:140])
    break
# cerco numeri id lunghi che possano essere id-documento
print("   display id nei link:", re.findall(r'papca/(?:display|download|allegato)/(\d+)', html)[:8])

print("\n### Cineca: link nella scheda", flush=True)
st, h, body, fu = documenti._get("https://unipi.amministrazionetrasparente.cineca.it/archivio105_procedure-dal-01012024_0_5350320_566_1.html")
html = body.decode("utf-8", "ignore")
print("   link_file:", lettori.link_file(html, fu)[:6])
print("   href con doc:", [a for a in re.findall(r'href=["\']([^"\']+)["\']', html, re.I) if re.search(r'allegat|download|\.pdf|documento|file', a, re.I)][:8])
