"""Diagnosi sul server italiano: come scarica i documenti la pagina SUAFF del Comune di Roma (codice della pagina e JSON)."""
import sys, re, json
sys.path.insert(0, "/opt/garapronta")
import documenti
B = "https://www.comune.roma.it/SUAFF-public/"
st, h, body, _ = documenti._get(B)
html = body.decode("utf-8", "ignore")
js = re.findall(r'(?:src|href)="([^"]+\.js)"', html)
print("js:", js)
visti, coda = set(), list(js)
while coda and len(visti) < 200:
    j = coda.pop(0)
    if j in visti:
        continue
    visti.add(j)
    st, h, b, _ = documenti._get(B + j)
    t = b.decode("utf-8", "ignore")
    # altri pezzi caricati dopo (chunk): nomi tipo 123.abcdef.js
    for c in re.findall(r'["/]((?:chunk|main|polyfills|scripts)-[A-Z0-9]{6,12}\.js)', t):
        coda.append(c)
    for m in re.finditer(r'.{0,160}(repositorydoc|repository-doc|/trasparenza"|urlTrasparenza|idDocumentoDownload|nomefileDownload|"/download"|"/scarica).{0,220}', t):
        print("  ", j, "::", m.group(0)[:450].replace("\n", " "))
print("file js letti:", len(visti))
st, h, body, _ = documenti._get(B + "suaff-npa-public/trasparenza/61205/repositorydoc?sezione=Pubblicazione&page=0&size=2", headers={"accept": "application/json"})
print("JSON:", body[:1200].decode("utf-8", "ignore"))
