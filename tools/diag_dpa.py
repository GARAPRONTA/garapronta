"""Diagnosi (28/12/2026): cosa riceve il nostro programma dai siti "Acquisti Telematici" (DigitalPA) per le gare PUBBLICHE.
Una gara alla volta, con una pausa, presentandosi come GaraPronta. Se il sito risponde con una verifica anti-robot lo scrive e si ferma lì:
non si aggira niente. Esito in docs/diag/dpa.txt."""
import base64, json, re, sys, time
sys.path.insert(0, "pipeline")
import documenti as D

GARE = ["https://portidiroma.acquistitelematici.it/tender/1122"]
out = [f"Si presenta come: {D.UA}", ""]
try:
    import urllib.request
    rb = urllib.request.urlopen(urllib.request.Request("https://portidiroma.acquistitelematici.it/robots.txt", headers={"User-Agent": D.UA}), timeout=30).read().decode("utf-8", "ignore")
    out += ["robots.txt:", rb[:1200], ""]
except Exception as e:
    out += [f"robots.txt: {e!r}", ""]
for u in GARE:
    radice, ide = re.match(r"(https?://[^/]+)/tender/(\d+)", u).groups()
    for nome, url in (("pagina della gara", u), ("pubblicazioni", f"{radice}/tender/publications/{ide}"), ("documentazione di gara", f"{radice}/tender-docs/{ide}")):
        try:
            st, hd, b, fin = D._get(url)
            t = b.decode("utf-8", "ignore") if isinstance(b, bytes) else str(b)
            titolo = re.search(r"<title[^>]*>(.*?)</title>", t, re.S)
            verifica = bool(re.search(r"captcha|anti.?robot|anti.?bot|verifica di sicurezza|challenge|are you human|cf-chl|Just a moment", t, re.I))
            mm = re.search(r'<dms-tender-fe-list[^>]*?\bdocs=["\']([A-Za-z0-9+/=]+)', t)
            ndocs = len(json.loads(base64.b64decode(mm.group(1)))) if mm else 0
            out.append(f"{nome}: {url}\n   stato {st} · {len(t)} caratteri · arrivo {fin[:90]}\n   titolo: {(titolo.group(1).strip()[:90] if titolo else '-')}\n   verifica anti-robot: {'SÌ' if verifica else 'no'} · elenco pubblicazioni: {ndocs} documenti · moduli nella pagina: {len(set(re.findall(r'/tender/moduli/[^\"]+', t)))}"
                       f" · altri file: {len(set(re.findall(r'/tender/documenti/[^\"]+|/file/download/[^\"]+|/tender-docs/[^\"]+download[^\"]*', t)))}")
            if len(t) < 3000:
                out.append("   risposta intera: " + re.sub(r"\s+", " ", t)[:1500])
                out.append("   intestazioni: " + "; ".join(f"{k}={str(v)[:70]}" for k, v in (hd.items() if hasattr(hd, "items") else []) if k.lower() in ("server", "content-type", "set-cookie", "x-robots-tag", "via", "cf-ray", "x-cache", "location"))[:500])
            if verifica or st != 200:
                out.append("   inizio della risposta: " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))[:300])
            if nome == "documentazione di gara" and not verifica:
                for m in list(re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', t, re.S))[:400]:
                    if re.search(r"download|documenti|moduli|\.pdf|\.zip|\.p7m|\.docx?", m.group(1), re.I):
                        out.append("      file: " + re.sub(r"<[^>]+>|\s+", " ", m.group(2)).strip()[:60] + " -> " + m.group(1)[:140])
                for m in list(re.finditer(r"<(dms-[a-z-]+|[a-z-]*tender[a-z-]*)\b([^>]{0,200})", t))[:8]:
                    out.append("      componente: " + m.group(1) + " " + re.sub(r'="[A-Za-z0-9+/=]{60,}"', '="(dati)"', m.group(2))[:160])
            if verifica:
                break
        except Exception as e:
            out.append(f"{nome}: {url}\n   errore {e!r}"[:300])
        time.sleep(6)
    out.append("")
    time.sleep(10)
open("docs/diag/dpa.txt", "w").write("\n".join(out) + "\n")
print("\n".join(out))
