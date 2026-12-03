"""Testo e link di una pagina come li vede il programma dei documenti (stessa sessione, redirect seguiti).
Uso: python3 tools/pagina_testo.py URL [parola ...]  → stampa il testo intorno alle parole e i link con quelle parole."""
import html, re, sys
sys.path.insert(0, "pipeline")
import documenti as D
u, parole = sys.argv[1], sys.argv[2:] or ["rettific", "sopralluog", "comunicaz", "avvis", "chiariment"]
for _ in range(4):
    r = D._get(u)
    t = r[2].decode("utf-8", "ignore") if isinstance(r[2], bytes) else str(r[2])
    if len(t.strip()) < 400 and t.strip().startswith("http"):
        D._referer[0] = u; u = t.strip(); continue
    break
print("STATO", r[0], "URL", r[3], "BYTE", len(t))
testo = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style).*?</\1>", " ", t))))
for p in parole:
    for m in list(re.finditer(p, testo, re.I))[:6]:
        print(f"[{p}] ...{testo[max(0, m.start()-300):m.end()+400]}...")
for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', t, re.S):
    tx = re.sub(r"<[^>]+>|\s+", " ", m.group(2)).strip()
    if any(re.search(p, tx + m.group(1), re.I) for p in parole):
        print("LINK:", tx[:100], "->", html.unescape(m.group(1))[:220])
