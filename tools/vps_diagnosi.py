"""Diagnosi sul server italiano: endpoint di download nel codice della pagina SUAFF di Roma."""
import sys, re
sys.path.insert(0, "/opt/garapronta")
import documenti
st, h, body, _ = documenti._get("https://www.comune.roma.it/SUAFF-public/")
html = body.decode("utf-8", "ignore")
js = re.findall(r'src="([^"]+\.js)"', html)
print("js:", js)
for j in js:
    st, h, b, _ = documenti._get("https://www.comune.roma.it/SUAFF-public/" + j)
    t = b.decode("utf-8", "ignore")
    for m in re.finditer(r"[^;{}]{0,160}(download|Download)[^;{}]{0,160}", t):
        s = m.group(0)
        if "repositorydoc" in s or "trasparenza" in s or "/download" in s or "idDocumento" in s:
            print("  ", j, "::", s[:330])
