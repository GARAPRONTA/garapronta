#!/usr/bin/env python3
"""GaraPronta — scaricamento documenti di gara.

Per ogni gara di LAVORI (bandi e indagini di mercato) di un giorno:
  1. apre il link ai documenti pubblicato su ANAC;
  2. trova i file con il lettore della piattaforma (TuttoGare, Maggioli PortaleAppalti, Traspare)
     o con il lettore generico; se la pagina è dinamica usa un browser automatico (Playwright);
  3. se la piattaforma blocca i server di GitHub, ripete passando dal proxy italiano di Apify;
  4. scarica i file (pdf, p7m, zip, doc), ne estrae il testo e salva testi/AAAA/MM/GG/<CIG>/.
Solo documenti pubblici: niente login, niente CAPTCHA, richieste lente.

Variabili: DATA (gg/mm/aaaa, default ieri), APIFY_TOKEN (opzionale, per il proxy), MAX_GARE.
"""
import shutil, base64, gzip, io, json, os, re, subprocess, sys, tempfile, time, zipfile
import urllib.request, urllib.error
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.parse import urljoin, urlparse, parse_qs, unquote

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36 GaraPronta/1.0 (+https://garapronta.github.io/garapronta/)"
def _memoria():
    try:
        return int(re.search(r"MemTotal:\s+(\d+)", open("/proc/meminfo").read()).group(1)) * 1024
    except Exception:
        return 4 << 30


# 23/12/2026: il limite era 300 MB e i progetti da 340-360 MB (Casoli, Castel Porziano) restavano fuori, computo compreso.
# Ora decide solo la memoria della macchina: circa 2 GB sui server GitHub. I file grandi si scaricano uno alla volta (file_grande).
MAX_ARCH = max(300 << 20, min(3 << 30, _memoria() // 7))      # archivi di progetto (anche annidati: zip dentro zip)
MAX_FILE = max(250 << 20, min(1 << 30, MAX_ARCH // 2))        # singolo documento
MAX_FILES = 2000    # tutti i documenti elencati sulla pagina (controllo certosino): nessun taglio
MAX_TESTO = 150_000_000         # caratteri salvati per gara (Cortona: 54 milioni, 111 file di progetto)
EST = (".pdf", ".p7m", ".zip", ".doc", ".docx", ".rtf", ".odt", ".xls", ".xlsx", ".ods")

PIATTAFORME = [  # (nome, test sul dominio/percorso, pattern dei link ai file)
    ("TuttoGare", lambda u: "tuttogare" in u, r"/?allegati/open\.php\?[^\"'\s<>]+"),
    ("Maggioli PortaleAppalti", lambda u: "portaleappalti" in u.lower() or "maggiolicloud" in u,
     r"[^\"'\s<>]*downloadDocumentoPubblico\.action[^\"'\s<>]*"),
    ("Traspare", lambda u: "traspare" in u, r"[^\"'\s<>]*fs_public_action\?do=download_document[^\"'\s<>]*"),
]

_proxy_url = None
SCADENZA = time.time() + 150   # tempo massimo per il browser nel processo di una gara
import threading
_browser_lock = threading.Lock()


def piattaforma(url):
    for nome, test, _ in PIATTAFORME:
        if test(url):
            return nome
    return urlparse(url).netloc


import http.cookiejar
_cookies = http.cookiejar.CookieJar()   # sessione della piattaforma (un processo = una gara)
_referer = [None]


_LUCCHETTO = [None]


def file_grande(lung):
    """Oltre 150 MB si lavora una gara alla volta (tra tutti i processi), per non finire la memoria. Si libera a fine processo."""
    if lung < 150 << 20 or _LUCCHETTO[0]:
        return
    try:
        import fcntl
        f = open("/tmp/gp_file_grandi.lock", "w")
        fcntl.flock(f, fcntl.LOCK_EX)
        _LUCCHETTO[0] = f
    except Exception:
        pass


def corpo(r, richiedi, limite):
    """Scarica il contenuto per intero: controlla la lunghezza dichiarata, riprende da dove si era interrotto e si ferma solo se
    il server è fermo o lentissimo (meno di 60 KB al secondo). richiedi(da) riapre la connessione dal byte indicato."""
    try:
        tot = int(r.headers.get("Content-Length") or 0) if not r.headers.get("Content-Encoding") else 0
    except ValueError:
        tot = 0
    if tot > limite:
        raise ValueError(f"file troppo grande ({tot >> 20} MB)")
    file_grande(tot)
    with tempfile.TemporaryFile() as f:
        n, inizio, tentativi, avuti = 0, time.time(), 0, 0
        while True:
            try:
                while True:
                    pezzo = r.read(1 << 20)
                    if not pezzo:
                        break
                    f.write(pezzo)
                    n += len(pezzo)
                    avuti += len(pezzo)
                    if n > limite:
                        raise ValueError(f"file troppo grande (oltre {limite >> 20} MB)")
                    passati = time.time() - inizio
                    if passati > 150 and avuti / passati < 60_000:
                        raise ValueError(f"server troppo lento ({n >> 20} MB in {passati:.0f} secondi)")
                if not tot or n >= tot:
                    break
            except (TimeoutError, OSError):
                if not tot:
                    raise
            tentativi += 1
            if tentativi > 6:
                raise ValueError(f"scaricamento interrotto a {n >> 20} MB su {tot >> 20}")
            time.sleep(3 * tentativi)
            try:
                r = richiedi(n)
                if getattr(r, "status", 200) != 206:       # il server non sa riprendere: si ricomincia da capo
                    f.seek(0); f.truncate(); n = 0
            except OSError:
                continue
        f.seek(0)
        return f.read()


def apri(url, proxy=False, max_bytes=MAX_FILE):
    h = {"user-agent": UA, "accept-language": "it-IT,it;q=0.9",
         "accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.8"}
    if _referer[0]:
        h["referer"] = _referer[0]
    handlers = [urllib.request.HTTPCookieProcessor(_cookies)]
    if proxy and _proxy_url:
        handlers.append(urllib.request.ProxyHandler({"http": _proxy_url, "https": _proxy_url}))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers=h)
    with opener.open(req, timeout=30) as r:
        riapri = lambda da: opener.open(urllib.request.Request(url, headers={**h, "Range": f"bytes={da}-"}), timeout=60)
        return corpo(r, riapri, max_bytes), r.headers, r.geturl()


def link_file(html, base, url_pagina):
    """Trova i link ai file nella pagina, con il lettore della piattaforma o quello generico."""
    html = unescape(html)
    trovati = []
    for nome, test, pat in PIATTAFORME:
        if test(url_pagina) or re.search(pat, html):
            trovati += re.findall(pat, html)
    for href in re.findall(r"href=[\"']([^\"']+)[\"']", html, re.I):
        h = href.lower()
        if h.split("?")[0].endswith(EST) or re.search(r"(download|scarica|getfile|allegato|attachment)[^/]*([?=&]|$)", h):
            if not re.search(r"(login|registra|password|javascript:|mailto:|#$|verifica)", h):
                trovati.append(href)
    def prio(h):
        n = h.lower()
        try:
            q = parse_qs(urlparse(h).query)
            if "filename" in q:
                n += base64.b64decode(q["filename"][0]).decode("utf-8", "ignore").lower()
        except Exception:
            pass
        for i, k in enumerate(["disciplinar", "invito", "bando", "avviso", "criteri", "capitolat", "elenco", "computo"]):
            if k in n:
                return i
        return 20 if re.search(r"progett|elaborat|tavol|esecutiv|\.zip", n) else 10
    trovati.sort(key=prio)
    out, visti = [], set()
    for t in trovati:
        u = urljoin(base, t.strip())
        u = re.sub(r";jsessionid=[^?]+", "", u)
        if u not in visti and urlparse(u).scheme in ("http", "https"):
            visti.add(u)
            out.append(u)
    return out[:40]


def nome_file(url, headers):
    cd = headers.get("content-disposition") or ""
    m = re.search(r"filename\*=UTF-8''([^;]+)", cd) or re.search(r'filename="?([^";]+)', cd)
    if m:
        return unquote(m.group(1)).strip()
    q = parse_qs(urlparse(url).query)
    if "filename" in q:  # TuttoGare: base64
        try:
            return base64.b64decode(q["filename"][0]).decode("utf-8", "ignore")
        except Exception:
            pass
    return unquote(os.path.basename(urlparse(url).path)) or "documento"



OCR_PAGINE = 25          # pagine massime lette con l'OCR per ogni PDF scansionato


def ocr_pdf(percorso):
    """Legge un PDF scansionato con Tesseract (italiano): immagini a 200 dpi delle prime OCR_PAGINE pagine."""
    if not shutil.which("tesseract"):
        return ""
    out = []
    with tempfile.TemporaryDirectory() as d:
        try:
            subprocess.run(["pdftoppm", "-r", "200", "-gray", "-l", str(OCR_PAGINE), "-png", percorso, f"{d}/p"],
                           capture_output=True, timeout=240)
            t0 = time.time()
            for img in sorted(os.listdir(d)):
                if time.time() - t0 > 150:
                    break
                r = subprocess.run(["tesseract", f"{d}/{img}", "-", "-l", "ita+eng", "--psm", "3"],
                                   capture_output=True, timeout=60)
                out.append(r.stdout.decode("utf-8", "ignore"))
        except Exception:
            pass
    return "\n\f".join(out)


def testo_da(nome, data):
    """Estrae il testo da pdf, p7m (firma digitale), zip, doc/docx, xls/xlsx/ods, txt/csv."""
    n = nome.lower()
    if n.endswith((".txt", ".csv")):           # testo semplice: si legge tutto
        for cod in ("utf-8", "cp1252", "latin-1"):
            try:
                return "txt", data.decode(cod)
            except UnicodeDecodeError:
                continue
    if data[:2] == b"PK" and not n.endswith((".docx", ".xlsx", ".odt")):
        out = []
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for i in z.infolist():
                if i.file_size < MAX_FILE:
                    out.append((i.filename, testo_da(i.filename, z.read(i))[1]))
        return "zip", "\n\n".join(f"### {f}\n{t}" for f, t in out if t)
    if n.endswith(".p7m") or data[:2] == b"\x30\x80" or (data[:1] == b"\x30" and b"PDF" not in data[:1024]):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(data)
        interno = b""
        for forma in ("DER", "PEM"):          # file firmato digitalmente (CAdES): estraggo il documento contenuto
            for cmd in ("cms", "smime"):
                r = subprocess.run(["openssl", cmd, "-verify", "-noverify", "-inform", forma, "-in", f.name],
                                   capture_output=True, timeout=60)
                if r.stdout:
                    interno = r.stdout
                    break
            if interno:
                break
        os.unlink(f.name)
        if not interno and data.lstrip()[:3] == b"MII":      # p7m in base64
            try:
                return testo_da(nome, base64.b64decode(re.sub(rb"\s+", b"", data)))
            except Exception:
                pass
        if not interno and b"%PDF" in data:                    # ultima strada: il PDF è dentro la busta così com'è
            a = data.find(b"%PDF")
            z = data.rfind(b"%%EOF")
            interno = data[a: z + 5] if z > a else data[a:]
        if interno:
            return testo_da(re.sub(r"\.p7m$", "", nome, flags=re.I), interno)
        return "p7m", ""
    if data[:4] == b"%PDF":
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            f.write(data)
        r = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", f.name, "-"], capture_output=True, timeout=120)
        testo = r.stdout.decode("utf-8", "ignore")
        righe = {x.strip() for x in testo.splitlines() if x.strip()}      # senza ripetizioni: il timbro del protocollo su ogni pagina di una scansione non è testo
        if sum(map(len, righe)) < 300 and tipo_doc(nome) not in ("progetto", "modulistica") and not _grafico(nome):
            testo = ocr_pdf(f.name) or testo      # PDF scansionato: lo leggo con l'OCR
        os.unlink(f.name)
        return "pdf", testo
    if data[:2] == b"PK" and n.endswith((".docx", ".odt")):     # Word/OpenOffice: il testo sta in un XML dentro lo ZIP
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                xml = z.read("word/document.xml" if n.endswith(".docx") else "content.xml").decode("utf-8", "ignore")
            xml = re.sub(r"</w:p>|</text:p>|</text:h>|<w:br/>|<w:tab/>", "\n", xml)
            t = unescape(re.sub(r"<[^>]+>", "", xml))
            if t.strip():
                return "doc", re.sub(r"\n{3,}", "\n\n", t)
        except Exception:
            pass
    if n.endswith(".rtf") and data[:5] == b"{\\rtf":
        t = re.sub(r"\\'([0-9a-f]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1252", "ignore"), data.decode("latin-1", "ignore"))
        t = re.sub(r"\\par[d]?|\\line", "\n", t)
        t = re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", t)
        if len(t.strip()) > 100:
            return "doc", t
    if n.endswith(".doc") and data[:4] == b"\xd0\xcf\x11\xe0" and (shutil.which("antiword") or shutil.which("catdoc")):
        with tempfile.NamedTemporaryFile(suffix=".doc", delete=False) as f:     # Word 97-2003
            f.write(data)
        prog = ["antiword", "-w", "0", f.name] if shutil.which("antiword") else ["catdoc", "-w", f.name]
        r = subprocess.run(prog, capture_output=True, timeout=60)
        os.unlink(f.name)
        t = r.stdout.decode("utf-8", "ignore")
        if t.strip():
            return "doc", t
    if n.endswith((".xls", ".xlsx", ".ods")) and shutil.which("soffice"):     # computo/elenco prezzi in Excel o Calc
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, re.sub(r"[^\w.]+", "_", os.path.basename(nome)) or "x.xlsx")
            open(p, "wb").write(data)
            subprocess.run(["soffice", "--headless", "--convert-to", "csv:Text - txt - csv (StarCalc):59,34,76,1,,0,false,true,false,false,false,-1",
                            "--outdir", d, p], capture_output=True, timeout=180)
            t = ""
            for x in sorted(os.listdir(d)):
                if x.endswith(".csv"):
                    t += open(os.path.join(d, x), encoding="utf-8", errors="ignore").read().replace(";", "  ") + "\n"
            if t.strip():   # numeri all'italiana (23.45 -> 23,45), come nei computi in PDF; i codici (A.01.02) restano
                return "xls", "[[foglio di calcolo]]\n" + re.sub(r"(?<![\w.])(\d+)\.(\d{1,4})(?![\w.])", r"\1,\2", t)
        return "xls", ""
    if n.endswith((".doc", ".docx", ".rtf", ".odt")):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, os.path.basename(nome) or "x.doc")
            open(p, "wb").write(data)
            subprocess.run(["soffice", "--headless", "--convert-to", "txt:Text", "--outdir", d, p],
                           capture_output=True, timeout=180)
            t = [x for x in os.listdir(d) if x.endswith(".txt")]
            return "doc", open(os.path.join(d, t[0]), encoding="utf-8", errors="ignore").read() if t else ""
    return "altro", ""


TIPI = [("relazione", r"relazione[\s_.-]*(tecnic|illustrativ|descrittiv|generale(?![\s_.-]*di[\s_.-]*calcol))|quadro esigenziale|\bdip\b|documento.{0,4}indirizzo"),
        ("disciplinare", r"disciplinar"), ("lettera_invito", r"lettera.{0,5}invito|invito"),
        ("bando", r"bando"), ("avviso", r"avviso|manifestazion|indagine"), ("capitolato", r"capitolat|csa\b"),
        ("computo", r"computo|\bc ?m ?e\b|metrico.?estim|stima.?lavori|\bcm\b|computi"), ("elenco_prezzi", r"elenco.{0,3}prezz"), ("dgue", r"dgue"),
        ("modulistica", r"modell|allegato|istanza|dichiaraz|modulo|offerta"), ("progetto", r"relazion|tavol|progett")]


def tipo_doc(nome):
    n = os.path.basename(nome).lower()
    n = re.sub(r"\.(pdf|p7m|docx?|xlsx?|odt|ods|rtf|zip|rar|7z)$", "", re.sub(r"\.(pdf|p7m|docx?|xlsx?)\.p7m$", "", n))
    n = re.sub(r"[_\-.]+", " ", n)          # "07_CME_ott2026" -> "07 cme ott2026": i separatori non devono nascondere le sigle
    for t, p in TIPI:
        if re.search(p, n):
            return t
    return "altro"


def tipo_da_testo(tipo, testo):
    """File con nomi in codice (cs02.pdf, tav14.pdf, G04.pdf): se il frontespizio dice "Computo metrico" o "Elenco prezzi"
    e dentro ci sono davvero gli importi, è quello. Un elenco elaborati che li cita soltanto non basta."""
    if tipo not in ("altro", "progetto") or not testo:
        return tipo
    testa = re.sub(r"\s+", " ", testo[:12000])[:1500]     # i PDF impaginati iniziano spesso con centinaia di spazi
    if re.search(r"compenso|parcella|onorari|corrispettiv[oi]\s+(per\s+)?(la\s+)?progettazion", testa, re.I):
        return tipo                                   # calcolo della parcella del progettista, non i lavori
    importi = len(re.findall(r"\d,\d\d\b", testo[:20000]))
    if re.search(r"computo\s+metric|stima\s+(dei\s+)?lavori", testa, re.I) and importi >= 20:
        return "computo"
    if re.search(r"elenco\s+(dei\s+)?prezzi", testa, re.I) and (importi >= 3 or re.search(r"\beuro\s+[a-z]", testo[:20000], re.I)):
        return "elenco_prezzi"
    # documenti che regolano la gara con nomi in codice ("su.38624.2026.prot.pdf"): li riconosco dalla prima pagina
    testa2 = re.sub(r"\s+", " ", testo[:8000])[:800]          # solo il frontespizio: un modulo che "cita" il disciplinare non è il disciplinare
    if re.search(r"\bmod(\.|ello)\s*\w|elenco\s+(degli\s+)?elaborati|dichiarazion|fac.?simile|schema\s+di\s+(domanda|offerta)", testa2, re.I):
        return tipo
    for t, rx in (("disciplinare", r"disciplinare\s+di\s+gara"), ("bando", r"bando\s+di\s+gara|bando[-\s]+disciplinare|riepilogo\s+dati\s+principali"),
                  ("lettera_invito", r"lettera\s+(di\s+)?invito"), ("capitolato", r"capitolato\s+speciale"),
                  ("relazione", r"relazione\s+(tecnic[ao]|generale|illustrativa|descrittiva)")):
        if re.search(rx, testa2, re.I):
            return t
    return tipo


PRIORITA = ["disciplinare", "lettera_invito", "bando", "avviso", "relazione", "capitolato", "elenco_prezzi", "computo", "altro", "modulistica", "dgue", "progetto"]


import lettori
lettori.UA = UA


_CATENE = {}


def _ssl_completo(url):
    """Siti con certificato configurato male (manca il certificato intermedio): come fanno i browser, scarico
    l'intermedio dall'indirizzo scritto nel certificato del sito (AIA) e lo uso SOLO se a sua volta è firmato
    da un'autorità riconosciuta dal sistema. La verifica TLS resta completa."""
    import ssl
    u = urlparse(url)
    chiave = (u.hostname, u.port or 443)
    if chiave in _CATENE:
        return _CATENE[chiave]
    ctx = None
    try:
        out = subprocess.run(["openssl", "s_client", "-connect", f"{u.hostname}:{u.port or 443}", "-servername", u.hostname,
                              "-showcerts"], input=b"", capture_output=True, timeout=20).stdout.decode("latin-1")
        pems = re.findall(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", out, re.S)
        testo = subprocess.run(["openssl", "x509", "-noout", "-text"], input=pems[0].encode(), capture_output=True,
                               timeout=10).stdout.decode()
        buoni = []
        for uri in re.findall(r"CA Issuers - URI:(\S+)", testo)[:2]:
            der = urllib.request.urlopen(urllib.request.Request(uri, headers={"user-agent": UA}), timeout=20).read()
            pem = der.decode() if der.startswith(b"-----") else subprocess.run(
                ["openssl", "x509", "-inform", "DER"], input=der, capture_output=True, timeout=10).stdout.decode()
            with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as f:
                f.write(pem)
            ok = subprocess.run(["openssl", "verify", f.name], capture_output=True, timeout=10)   # firmato da una radice di sistema?
            os.unlink(f.name)
            if ok.returncode == 0 and pem.strip():
                buoni.append(pem)
        if buoni:
            ctx = ssl.create_default_context()
            for pem in buoni:
                ctx.load_verify_locations(cadata=pem)
    except Exception:
        ctx = None
    _CATENE[chiave] = ctx
    return ctx


def _get(url, method="GET", data=None, headers=None, _ctx=None):
    """get() per i lettori: sessione con cookie e referer, come un browser.
    Maggioli PortaleAppalti: se il PDF 'senza busta di firma' (pos=1) non c'è, il portale offre solo il file firmato
    (pos=0, .p7m): si prende quello, che il programma apre lo stesso (Pescara, Patto di integrità di Montesilvano, 8/12/2026)."""
    r = _get1(url, method, data, headers, _ctx)
    if (r[0] != 200 or not r[2] or "text/html" in r[1].get("content-type", "")) and \
            "FirmaDigitale/downloadDocumentoPubblico.action" in url and "pos=1" in url:
        r0 = _get1(url.replace("pos=1", "pos=0"), method, data, headers, _ctx)
        if r0[0] == 200 and r0[2]:
            return r0
    return r


def _indirizzo(u):
    """Spazi, accenti e parentesi negli indirizzi ("Progetto Bando per sito2.pdf"): si scrivono come li scrive un browser."""
    return urllib.parse.quote(u.strip(), safe=":/?&=%#+,;@~!$'()*[]")


def _get1(url, method="GET", data=None, headers=None, _ctx=None):
    url = _indirizzo(url)
    h = {"user-agent": UA, "accept-language": "it-IT,it;q=0.9",
         "accept": "text/html,application/xhtml+xml,application/pdf,application/json,*/*;q=0.8"}
    if _referer[0]:
        h["referer"] = _referer[0]
    h.update(headers or {})
    gestori = [urllib.request.HTTPCookieProcessor(_cookies)]
    if _ctx is not None:
        gestori.append(urllib.request.HTTPSHandler(context=_ctx))
    opener = urllib.request.build_opener(*gestori)
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with opener.open(req, timeout=60) as r:
            riapri = lambda da: opener.open(urllib.request.Request(url, data=data, headers={**h, "Range": f"bytes={da}-"}, method=method), timeout=60)
            buf = corpo(r, riapri, MAX_ARCH)
            hd = {k.lower(): v for k, v in r.headers.items()}
            if "text/html" in hd.get("content-type", ""):
                _referer[0] = r.geturl()
            return r.status, hd, buf, r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, b"", url
    except urllib.error.URLError as e:
        if _ctx is None and "CERTIFICATE_VERIFY_FAILED" in str(e) and url.startswith("https"):
            ctx = _ssl_completo(url)
            if ctx is not None:
                return _get(url, method, data, headers, _ctx=ctx)
        raise


COOKIE_NO = ("Solo cookies tecnici", "Solo cookie tecnici", "Rifiuta", "Rifiuta tutti", "Rifiuto", "Accetta solo necessari",
             "Solo necessari", "Accetto i cookie", "Ho capito", "OK")   # prima le scelte più riservate
CLICCABILI = ("a, label, span, button, td, li, div[onclick], [data-chiave-allegato]")
EST_RE = re.compile(r"\.(pdf|p7m|zip|7z|rar|docx?|odt|rtf|xlsx?|ods)\s*(\(.*\))?\s*$", re.I)


def _cookie_e_sezione(pg):
    for t in COOKIE_NO:
        try:
            pg.get_by_role("button", name=t, exact=True).first.click(timeout=800)
            break
        except Exception:
            pass
    for t in ("Documenti di gara", "Documentazione di gara", "Documentazione", "Documenti", "Allegati",
              "Allegati dell'Avviso", "Atti di gara"):
        try:
            pg.get_by_text(t, exact=True).first.click(timeout=1500)
            pg.wait_for_timeout(2500)
            break
        except Exception:
            pass


PRIMA = re.compile(r"comput|prezz|capitolat|disciplinar|bando|lettera|progett|esecutiv|quadro|stima|\.zip|\.rar|\.7z", re.I)


def _priorita(x):
    """Prima i documenti che servono (computo, elenco prezzi, capitolato, disciplinare, archivi di progetto)."""
    t = x if isinstance(x, str) else " ".join(str(v) for v in x[:2] if isinstance(v, str))
    return 0 if PRIMA.search(unquote(t)) else 1


def _scarica_pagina(pg, ctx, t0):
    """Scarica gli allegati della pagina aperta: prima i link veri (stessi cookie), poi le voci con nome di file."""
    files = []
    html = pg.content()
    for fr in pg.frames[1:]:
        try:
            html += fr.content()
        except Exception:
            pass
    links = sorted(lettori.link_file(html, pg.url), key=_priorita)
    for u in links:
        if len(files) >= MAX_FILES or time.time() - t0 > 480:
            break
        try:
            r = ctx.request.get(u, timeout=60000, headers={"referer": pg.url})
            body = r.body()
            ct = r.headers.get("content-type", "")
            if r.ok and body and len(body) < MAX_ARCH and ("text/html" not in ct or body[:4] == b"%PDF"):
                files.append((nome_file(u, {k.lower(): v for k, v in r.headers.items()}), body))
                continue
        except Exception:
            pass
        # come una persona: clic su un link nella pagina, con la rete di Chrome (certificati, cookie, sessione)
        try:
            with pg.expect_download(timeout=25000) as dl:
                pg.evaluate("u => { const a = document.createElement('a'); a.href = u; a.target = '_self';"
                            " document.body.appendChild(a); a.click(); }", u)
            d = dl.value
            files.append((d.suggested_filename or nome_file(u, {}), open(d.path(), "rb").read()))
        except Exception:
            continue
    if files:
        return links, files
    cand = pg.locator(CLICCABILI).filter(has_text=EST_RE)
    visti, n = set(), 0
    for i in range(min(cand.count(), 120)):
        if n >= MAX_FILES or time.time() - t0 > 480:
            break
        el = cand.nth(i)
        try:
            testo = el.inner_text(timeout=1000).strip()
        except Exception:
            continue
        if not EST_RE.search(testo) or len(testo) > 200 or testo in visti or "\n" in testo:
            continue
        visti.add(testo)
        try:
            with pg.expect_download(timeout=12000) as dl:
                el.click(timeout=4000)
                pg.wait_for_timeout(1500)
                for b in ("Download", "Scarica", "Scarica file", "Conferma"):   # finestra con il pulsante di download (JAGGAER)
                    try:
                        pg.get_by_role("button", name=b, exact=True).last.click(timeout=1500)
                        break
                    except Exception:
                        continue
            d = dl.value
            files.append((d.suggested_filename or testo, open(d.path(), "rb").read()))
            n += 1
            for b in ("Chiudi", "Annulla"):
                try:
                    pg.get_by_role("button", name=b, exact=True).last.click(timeout=800)
                    break
                except Exception:
                    continue
            continue
        except Exception:
            pass
        try:     # window.open: il file si apre in una nuova scheda
            nuove = [x for x in ctx.pages if x is not pg]
            if nuove:
                u = nuove[-1].url
                for x in nuove:
                    x.close()
                if u.startswith("http"):
                    r = ctx.request.get(u, timeout=60000, headers={"referer": pg.url})
                    if r.ok and r.body():
                        files.append((testo, r.body()))
                        n += 1
        except Exception:
            pass
    return links, files


SEZIONI_BANDI = ("Amministrazione trasparente", "Amministrazione Trasparente", "Bandi di gara e contratti", "Albo pretorio", "Albo Pretorio", "Bandi e avvisi", "Bandi e avvisi in corso", "Bandi di gara", "Gare in corso", "Procedure in corso",
                 "Bandi", "Gare", "Avvisi e gare attive", "Elenco bandi e avvisi in corso lavori", "Bandi aperti")


def _trova_gara(pg, cig, titolo):
    """Il link dell'ente porta alla home: entra nella sezione bandi, cerca il CIG (o il titolo) e apre la gara."""
    parole = [w for w in re.findall(r"[a-zà-ù]{6,}", (titolo or "").lower())][:8]
    # codice interno dell'ente nel titolo ANAC (es. Anas "DG 57/26", "CTACQ005-26"): sulla lista del portale c'è uguale
    codice = re.search(r"\b([A-Z]{1,8}\s?\d{1,5}[/-]\d{2,4})\b", titolo or "")
    codice = re.sub(r"\s+", " ", codice.group(1)) if codice else None
    for giro in range(3):
        if codice:
            try:
                a = pg.locator(f"a:has-text('{codice}')").first
                if a.count():
                    a.click(timeout=4000)
                    pg.wait_for_timeout(5000)
                    _tr(f"[trova] codice {codice} trovato e aperto: {pg.url[:120]}")
                    return True
                _tr(f"[trova] codice {codice} non presente nella pagina {pg.url[:100]} (link: {pg.locator('a').count()})")
            except Exception as e:
                _tr(f"[trova] codice {codice}: {e!r}")
        testo = (pg.inner_text("body") or "") if pg else ""
        if cig and cig in testo:
            # il link più vicino al CIG
            try:
                riga = pg.locator(f"tr:has-text('{cig}'), li:has-text('{cig}'), div.card:has-text('{cig}'), article:has-text('{cig}')").last
                a = riga.locator("a").first
                a.click(timeout=4000)
                pg.wait_for_timeout(4000)
                return True
            except Exception:
                pass
        # casella di ricerca: scrivo il CIG come farebbe una persona
        for sel in ("input[type=search]", "input[name*=cerca i]", "input[name*=search i]", "input[placeholder*=cerca i]",
                    "input[placeholder*=CIG i]", "input[name*=cig i]", "input[id*=cig i]"):
            try:
                box = pg.locator(sel).first
                if box.count() and box.is_visible():
                    box.fill(cig, timeout=2000)
                    box.press("Enter")
                    pg.wait_for_timeout(5000)
                    if cig in (pg.inner_text("body") or ""):
                        break
            except Exception:
                continue
        if cig and cig in (pg.inner_text("body") or ""):
            continue
        # link con molte parole del titolo
        if parole:
            migliore, punti = None, 2
            anchors = pg.locator("a")
            for k in range(min(anchors.count(), 800)):
                try:
                    t = anchors.nth(k).inner_text(timeout=300).lower()
                except Exception:
                    continue
                p = sum(w in t for w in parole)
                if p > punti:
                    migliore, punti = anchors.nth(k), p
            if migliore is not None:
                try:
                    migliore.click(timeout=4000)
                    pg.wait_for_timeout(4000)
                    return True
                except Exception:
                    pass
        # entro nella sezione bandi e riprovo
        mosso = False
        for t in SEZIONI_BANDI:
            for loc in (pg.get_by_role("link", name=t, exact=True), pg.get_by_text(t, exact=True)):
                try:
                    loc.first.click(timeout=1500)
                    pg.wait_for_timeout(4000)
                    mosso = True
                    break
                except Exception:
                    continue
            if mosso:
                break
        if not mosso:
            return False
    return False


TRACCIA = []     # passi del browser su JAGGAER e simili: finiscono nel rapporto della gara (diagnosi senza registri)


def _tr(msg):
    TRACCIA.append(str(msg)[:200])
    print(msg, file=sys.stderr)


_JAG_CACHE = {}


def _jaggaer_allegati(pg, ctx):
    """JAGGAER (Anas, Acea, FS...): nella pagina della gara gli allegati sono 10 per pagina ("Allegati successivi" ->
    detail.si?inReloadForPaging=true&currentPageNumber=N; oltre l'ultima la piattaforma ripete l'ultima pagina).
    Si scaricano con i link DownloadProxy nella STESSA visita (il link diretto alla gara risponde 401).
    Studiato a mano sul portale Anas il 19/12/2026 (DG 57/26: 45 allegati su 5 pagine)."""
    m = re.search(r"(https?://[^/]+)(/esop/toolkit/opportunity/(?:current|past|ns)/(\d+)/detail\.si)", pg.url)
    if not m:
        return []
    base, det = m.group(1), m.group(1) + m.group(2)
    visti, voci = set(), []
    for n in range(1, 60):
        try:
            r = ctx.request.get(f"{det}?inReloadForPaging=true&currentPageNumber={n}", timeout=60000, headers={"referer": pg.url})
            h = r.text() if r.ok else ""
        except Exception:
            break
        nuovi = [(unescape(u), re.sub(r"<[^>]+>|\s+", " ", t).strip())
                 for u, t in re.findall(r'href="(/esop/toolkit/DownloadProxy/[^"]+)"[^>]*>(.*?)</a>', h, re.S)]
        nuovi = [(u, t) for u, t in nuovi if u not in visti]
        if not nuovi:
            break
        for u, t in nuovi:
            visti.add(u)
            voci.append((base + u, t))
    if not voci:
        return _jaggaer_riepiloghi(pg, ctx, base, det)
    if det in _JAG_CACHE:          # lotti della stessa gara (Anas DG 57/26: 12 lotti, stessi 45 allegati): una visita sola
        files = _JAG_CACHE[det]
        _tr(f"[jaggaer] allegati già scaricati per un altro lotto della stessa gara ({len(files)})")
        lettori.ELENCATI[:] = list(dict.fromkeys(lettori.ELENCATI + [u for u, _ in voci]))
        return list(files)
    # Con calma, come una persona: il portale Anas regge circa 20 file al minuto. Più veloce risponde "429 troppe richieste"
    # e poi chiude la sessione (401) e rientrare subito non basta (403). Verificato il 20/12/2026: con 1,5 s di pausa
    # mancavano gli ultimi 5 (elenco prezzi, CSA norme tecniche, tipologici); con 3 s arrivano tutti i 45.
    files, persi, peso, da = [], [], 0, time.time()
    for i, (u, t) in enumerate(voci[:MAX_FILES]):
        if time.time() - da > 3000:      # resta il tempo per leggere quello che è già sceso
            persi.append(f"{t[:60]} (tempo finito)")
            continue
        if i:
            time.sleep(3.0)
        b, cd, stato = b"", "", 0
        for prova in range(4):
            try:
                # il file si scarica a pezzi con la stessa visita (stessi cookie): il browser tiene tutto in memoria e con gli zip
                # molto grandi si chiudeva, perdendo anche gli allegati già presi (Invitalia 20646, 34 allegati, 25/12/2026)
                if prova == 0:
                    ck = "; ".join(f"{c['name']}={c['value']}" for c in ctx.cookies(u))
                    stato, hd, corpo_file, _ = _get(u, headers={"referer": det, "cookie": ck})
                    if stato == 200 and corpo_file and "text/html" not in hd.get("content-type", ""):
                        b, cd = corpo_file, hd.get("content-disposition", "")
                        break
                    if stato in (429, 503):
                        time.sleep(45)
                    continue
                r = ctx.request.get(u, timeout=120000, headers={"referer": det})
                stato = r.status
                if r.ok:
                    b = r.body()
                    cd = r.headers.get("content-disposition", "")
                    break
                if stato in (429, 503, 401):
                    try:
                        attesa = int(r.headers.get("retry-after", "0"))
                    except ValueError:
                        attesa = 0
                    time.sleep(min(120, max(attesa, 45 * (prova + 1))))
                    continue
                break
            except Exception as e:
                stato = repr(e)[:60]
                time.sleep(10)
        if not b or len(b) > MAX_ARCH:
            persi.append(f"{t[:60]} ({stato if not b else 'troppo grande'})")
            continue
        if peso + len(b) > _memoria() // 4:      # gare con decine di zip enormi (Invitalia 20646): oltre questa soglia la macchina si spegneva
            persi.append(f"{t[:60]} (gara troppo pesante: {len(b) >> 20} MB oltre la memoria disponibile)")
            continue
        peso += len(b)
        nm = re.search(r"filename\*=UTF-8''([^;]+)|filename=\"?([^\";]+)", cd)
        nome = unquote((nm.group(1) or nm.group(2)) if nm else t) or "allegato"
        files.append((nome, b))
    if persi:
        _tr("[jaggaer] non scaricati: " + "; ".join(persi)[:900])
    _JAG_CACHE[det] = list(files)
    _tr(f"[jaggaer] {len(voci)} allegati elencati, {len(files)} scaricati ({pg.url[:120]})")
    lettori.ELENCATI[:] = list(dict.fromkeys(lettori.ELENCATI + [u for u, _ in voci]))
    return files


def _jaggaer_riepiloghi(pg, ctx, base, det):
    """JAGGAER del gruppo Acea (procurement-gruppoacea.app.jaggaer.com, gare "ns"): la pagina della gara non ha allegati
    pubblici. Ogni lotto (RdO) ha un riepilogo pubblico con dati generali, chiusura, strategia di aggiudicazione e l'elenco
    degli allegati, che però si scaricano solo da registrati. Si scaricano i riepiloghi in PDF (pubblici) e si annotano i
    nomi degli allegati riservati. Studiato a mano il 20/12/2026 (Acea Ato 2, gara 20650 relining: 5 RdO)."""
    if det in _JAG_CACHE:
        return list(_JAG_CACHE[det])
    try:
        h = pg.content()
    except Exception:
        h = ""
    ids = list(dict.fromkeys(re.findall(r"publicRfqSummaryReport\.do\?rfqId=(rfq_\d+)", h)))[:20]
    files, riservati = [], []
    for i, rid in enumerate(ids):
        if i:
            time.sleep(1.5)
        u = f"{base}/esop/toolkit/negotiation/rfq/publicRfqSummaryReport.do?rfqId={rid}"
        try:
            r = ctx.request.get(u, timeout=60000, headers={"referer": det})
            if r.ok:
                riservati += [unescape(re.sub(r"\s+", " ", x)).strip() for x in
                              re.findall(r"<td>([^<>]{3,160}\.(?:pdf|p7m|zip|docx?|xlsx?|rar|7z))</td>", r.text(), re.I)]
            time.sleep(1.0)
            r = ctx.request.get(u + "&downloadFormat=pdf&userAct=&zoomFactor=0", timeout=60000, headers={"referer": det})
            b = r.body() if r.ok else b""
            if b[:4] == b"%PDF":
                files.append((f"Riepilogo pubblico {rid}.pdf", b))
        except Exception as e:
            print(f"[jaggaer] riepilogo {rid} non scaricato: {e!r}"[:160], file=sys.stderr)
    riservati = list(dict.fromkeys(riservati))
    _tr(f"[jaggaer] nessun allegato pubblico: scaricati {len(files)} riepiloghi pubblici dei lotti su {len(ids)}"
        + (f"; {len(riservati)} allegati riservati ai registrati: " + "; ".join(riservati)[:700] if riservati else ""))
    _JAG_CACHE[det] = list(files)
    return files


def browser_scarica(url, cig="", titolo=""):
    """Browser automatico, come una persona: apre la pagina (segue i reindirizzamenti), chiude l'avviso cookie
    con la scelta più riservata, apre la sezione documenti e scarica gli allegati pubblici.
    Se la pagina è la home dell'ente o della piattaforma, cerca la gara per CIG o titolo e la apre."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [], []
    files, links, rete = [], [], []

    def _guarda(resp):
        try:
            ct = (resp.headers or {}).get("content-type", "")
            u = resp.url
            if os.environ.get("DEBUG_BROWSER") and resp.request.resource_type in ("xhr", "fetch"):
                corpo = ""
                try:
                    corpo = resp.text()[:1500] if "json" in ct or "xml" in ct else ""
                    if "graphql" in u:
                        corpo = f"REQ={(resp.request.post_data or '')[:1500]} RESP={corpo}"
                except Exception:
                    pass
                print(f"[rete] {resp.request.method} {resp.status} {ct[:30]} {u[:160]} {corpo!r}", file=sys.stderr)
            if resp.request.resource_type in ("document", "xhr", "fetch") and resp.ok and (
                    "pdf" in ct or "zip" in ct or "octet-stream" in ct or "msword" in ct
                    or "officedocument" in ct or EST_RE.search(u.split("?")[0])):
                rete.append(u)
        except Exception:
            pass

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=UA, locale="it-IT", accept_downloads=True)
        pg = ctx.new_page()
        pg.on("response", _guarda)
        t0 = time.time()
        try:
            lento = "/esop/" in url     # JAGGAER (Anas, Acea, FS, eAppalti FVG): la pagina pubblica si carica in più passaggi
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            if cig and "/esop/" not in url and (urlparse(url).path in ("", "/") or re.fullmatch(r"/web/[\w-]+\.html", urlparse(url).path)):
                pg.wait_for_timeout(3000)
                _tr(f"[browser] aperta {pg.url[:120]} · titolo {pg.title()[:60]!r}")
                try:      # home di un portale JAGGAER: la gara sta nell'elenco pubblico "Gare in corso"
                    if pg.locator("a[href*='/esop/'], a[href*='bandi_avvisi']").count():
                        base_j = f"{urlparse(pg.url).scheme}://{urlparse(pg.url).netloc}"
                        rj = pg.goto(base_j + "/esop/guest/go/public/opportunity/current", wait_until="domcontentloaded", timeout=60000)
                        lento = True
                        pg.wait_for_timeout(6000)
                        _tr(f"[jaggaer] risposta {rj.status if rj else '-'} · ora su {pg.url[:110]} · titolo {pg.title()[:60]!r} · "
                            f"testo {(pg.inner_text('body') or '')[:160]!r}")
                        _tr(f"[jaggaer] home -> elenco gare in corso: {pg.url[:120]} · link nella pagina: {pg.locator('a').count()}")
                    else:
                        _tr(f"[jaggaer] home senza link esop/bandi_avvisi: {pg.url[:120]} · link: {pg.locator('a').count()} · "
                            f"testo: {(pg.inner_text('body') or '')[:120]!r}")
                except Exception as e:
                    _tr(f"[jaggaer] elenco non aperto: {e!r}")
            for _ in range(12):
                pg.wait_for_timeout(5000 if lento else 2500)
                try:
                    pg.get_by_text("Continua il caricamento della pagina in background").first.click(timeout=300)
                except Exception:
                    pass
                if pg.locator("a").count() > 15:
                    break
            casa = bool(cig) and "/opportunity/" not in pg.url and lettori.pagina_generica(pg.url, pg.content(), titolo) and cig not in (pg.inner_text("body") or "")
            links, files = ([], _jaggaer_allegati(pg, ctx)) if "/opportunity/" in pg.url and "detail.si" in pg.url else ([], [])
            if not files and not casa:
                links, files = _scarica_pagina(pg, ctx, t0)          # prima così com'è (JAGGAER: i link sono già lì)
            if not files and not casa:
                _cookie_e_sezione(pg)
                links, files = _scarica_pagina(pg, ctx, t0)
            if not files and cig and _trova_gara(pg, cig, titolo):
                pg.wait_for_timeout(3000)
                if "/opportunity/" in pg.url and "detail.si" in pg.url:      # JAGGAER: tutte le pagine di allegati
                    files = _jaggaer_allegati(pg, ctx)
                if not files:
                    _cookie_e_sezione(pg)
                    links, files = _scarica_pagina(pg, ctx, time.time())
            if not files and rete and not casa:      # documenti che la pagina stessa ha caricato (portali con elenco via JavaScript)
                for u in dict.fromkeys(rete):
                    if len(files) >= MAX_FILES:
                        break
                    try:
                        r = ctx.request.get(u, timeout=60000, headers={"referer": pg.url})
                        if r.ok and r.body() and len(r.body()) < MAX_ARCH:
                            files.append((nome_file(u, {k.lower(): v for k, v in r.headers.items()}), r.body()))
                    except Exception:
                        continue
            if os.environ.get("DEBUG_BROWSER"):
                print(f"[browser] {pg.url[:120]} a={pg.locator('a').count()} link={len(links)} file={len(files)} "
                      f"testo={(pg.inner_text('body') or '')[:300]!r}", file=sys.stderr)
        except Exception as e:
            if os.environ.get("DEBUG_BROWSER"):
                print(f"[browser] errore {url[:100]}: {e!r}"[:500], file=sys.stderr)
        finally:
            b.close()
    return links, files


JS_START = lettori.JS_START


def browser_start(url):
    """START Toscana: apre la scheda con Chrome e scarica gli allegati pubblici cliccandoli, come un utente."""
    if not re.search(r"/tenders/[0-9]{6}-[0-9]{4}", url):
        return []
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    files = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=UA, locale="it-IT", accept_downloads=True)
        pg = ctx.new_page()
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=120000)
            pg.wait_for_timeout(8000)
            cand = pg.locator("a").filter(has_text=re.compile(r"\.(pdf|p7m|zip|7z|docx?|odt|rtf|xlsx?|ods)\s*$", re.I))
            nomi = []
            for i in range(min(cand.count(), 40)):
                t = cand.nth(i).inner_text().strip()
                if t and t not in [n for n, _ in nomi]:
                    nomi.append((t, i))
            nomi.sort(key=lambda x: lettori._prio(x[0]))
            t0 = time.time()
            for nome, i in nomi[:MAX_FILES]:
                if time.time() - t0 > 170:
                    break
                try:
                    with pg.expect_download(timeout=40000) as dl:
                        cand.nth(i).click(timeout=5000)
                    d = dl.value
                    files.append((d.suggested_filename or nome, open(d.path(), "rb").read()))
                except Exception:
                    continue
        finally:
            b.close()
    return files



def browser_mepa(url):
    """Acquisti in Rete (Consip/MEPA): i documenti delle gare sono pubblici, ognuno in un riquadro con un pulsante e il nome del file.
    Il programma generico non li vedeva (niente link, solo pulsanti) e la scheda diceva "non pubblicati" (Demanio, 23/12/2026).
    Nessun accesso e nessun trucco: se il sito non risponde o chiede una verifica, ci si ferma."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    files, nome_doc = [], re.compile(r"\.(pdf|p7m|zip|7z|rar|docx?|odt|rtf|xlsx?|ods|txt|xml)\s*$", re.I)
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=UA, locale="it-IT", accept_downloads=True, viewport={"width": 1300, "height": 1000})
        pg = ctx.new_page()
        try:
            r = pg.goto(url, wait_until="domcontentloaded", timeout=120000)
            nomi = pg.locator("p").filter(has_text=nome_doc)
            try:
                nomi.first.wait_for(state="attached", timeout=60000)
            except Exception:
                _tr(f"[mepa] nessun documento nella pagina (risposta {r.status if r else '?'}): {pg.title()[:80]}")
            pg.wait_for_timeout(2500)
            try:
                pg.get_by_text("CHIUDI", exact=True).first.click(timeout=2000)        # avviso sui cookie tecnici
            except Exception:
                pass
            t0, visti = time.time(), set()
            schede = [None] + [t for t in ("Altra documentazione", "Chiarimenti", "Rettifiche", "Comunicazioni") if pg.get_by_role("link", name=t).count()]
            for tab in schede:
                if tab:
                    try:
                        pg.get_by_role("link", name=tab).first.click(timeout=4000)
                        pg.wait_for_timeout(2500)
                    except Exception:
                        continue
                for i in range(nomi.count()):
                    el = nomi.nth(i)
                    try:
                        nome = el.inner_text(timeout=3000).strip()
                    except Exception:
                        continue
                    if not nome or not el.is_visible():
                        continue
                    btn = el.locator("xpath=ancestor::*[.//button or .//a][1]").locator("button, a").first
                    chiave = (nome, (btn.inner_text(timeout=2000) or "").strip(), i)
                    if chiave in visti or time.time() - t0 > 3000:
                        continue
                    visti.add(chiave)
                    lettori.ELENCATI.append(f"mepa:{i}:{nome}")
                    for prova in (1, 2):
                        try:
                            with pg.expect_download(timeout=180000) as dl:
                                btn.click(timeout=8000)
                            d = dl.value
                            dati = open(d.path(), "rb").read()
                            if not dati or dati[:15].lower().startswith(b"<!doctype html"):
                                raise ValueError("il sito non dà il file")
                            files.append((d.suggested_filename or nome, dati))
                            break
                        except Exception as e:
                            if prova == 2:
                                NON_SCESI.append(f"{nome[:90]}: {str(e).splitlines()[0][:80] or type(e).__name__}")
                                _tr(f"[mepa] {nome[:70]}: {str(e).splitlines()[0][:110]}")
                            pg.wait_for_timeout(3000)
                    pg.wait_for_timeout(1200)
            PAGINA_TESTO[0] = pg.locator("main").first.inner_text(timeout=5000) if pg.locator("main").count() else ""
            _tr(f"[mepa] {len(visti)} documenti elencati, {len(files)} scaricati")
        except Exception as e:
            _tr(f"[mepa] {type(e).__name__}: {str(e).splitlines()[0][:140]}")
        finally:
            b.close()
    return files


def browser_net4market(url, cig, titolo=""):
    """Net4market (app.albofornitori.it): l'ente dà il link alla pagina iniziale, dove c'è l'elenco pubblico "bandi e avvisi in corso".
    Si apre il dettaglio delle gare finché si trova il nostro CIG e si scaricano gli allegati pubblici. Nessun accesso."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    files = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=UA, locale="it-IT", accept_downloads=True, viewport={"width": 1500, "height": 1000})
        pg = ctx.new_page()
        def righe():      # righe dell'elenco: hanno due date (apertura e chiusura) e un pulsante
            return pg.evaluate("""() => { const out = []; document.querySelectorAll('tr').forEach(r => {
                const t = r.innerText.replace(/\\s+/g, ' ').trim(), n = r.querySelectorAll('tr').length;
                if ((t.match(/\\d\\d\\/\\d\\d\\/\\d{4}/g) || []).length >= 1 && r.cells.length === 7 && t.length < 1500 && r.offsetParent && r.querySelector('table') && r.cells.length >= 6) { r.setAttribute('data-gp', out.length); out.push(t); } });
                return out; }""")
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=90000)
            R = []
            for _ in range(15):
                pg.wait_for_timeout(2000)
                R = righe()
                if R or (cig and cig in (pg.inner_text("body") or "")):
                    break
            _tr(f"[net4market] {len(R)} gare in elenco su {pg.url[:90]}")
            # alcuni enti dividono l'elenco: "in corso servizi" e "in corso lavori" (Commissario dissesto Sicilia)
            schede = pg.get_by_text(re.compile(r"^\s*Elenco bandi e avvisi in corso.*", re.I))
            trovata, n_schede = False, max(1, schede.count())
            for k in range(n_schede):
                if k:
                    try:
                        schede.nth(k).click(timeout=5000)
                        pg.wait_for_timeout(4000)
                    except Exception:
                        continue
                R = righe()
                _tr(f"[net4market] scheda {k + 1}: {len(R)} gare")
                for x in sorted(range(len(R)), key=lambda i: (cig not in R[i], -lettori.somiglia(titolo, R[i])))[:12]:
                    righe()
                    try:
                        pg.locator(f"tr[data-gp='{x}'] td table").last.click(timeout=8000)
                    except Exception:
                        continue
                    for _ in range(8):
                        pg.wait_for_timeout(1500)
                        corpo_t = pg.inner_text("body") or ""
                        if cig in corpo_t and "Tipo allegato" in corpo_t:
                            trovata = True
                            break
                    if trovata:
                        break
                    try:      # non è lei: torno all'elenco
                        schede.nth(k).click(timeout=4000)
                        pg.wait_for_timeout(1500)
                    except Exception:
                        break
                if trovata:
                    break
            if not trovata:
                _tr("[net4market] CIG non trovato tra le gare in corso")
                return []
            pg.wait_for_timeout(2500)
            PAGINA_TESTO[0] = pg.inner_text("body")
            # allegati: 5 colonne (pulsante, tipo, descrizione, numero, data); numero e data a volte mancano (Siracusa)
            nomi = pg.evaluate("""() => { const out = []; document.querySelectorAll('tr').forEach(r => { const c = r.cells;
                if (c.length === 5 && r.offsetParent && c[0].querySelector('table') && !c[0].innerText.trim() && c[1].innerText.trim() && c[2].innerText.trim() && !c[4].querySelector('table')) {
                  r.setAttribute('data-all', out.length); out.push((c[2].innerText + ' (' + c[1].innerText + ')').replace(/\\s+/g, ' ').trim()); } }); return out; }""")
            lettori.ELENCATI[:] = [f"net4market:{i}:{t}" for i, t in enumerate(nomi)]
            for i, t in enumerate(nomi):
                for prova in (1, 2):
                    try:
                        el = pg.locator(f"tr[data-all='{i}'] td table").first
                        el.scroll_into_view_if_needed(timeout=5000)
                        with pg.expect_download(timeout=180000) as dl:
                            el.click(timeout=8000)
                        d = dl.value
                        files.append((d.suggested_filename or t, open(d.path(), "rb").read()))
                        break
                    except Exception as e:
                        if prova == 2:
                            NON_SCESI.append(f"{t[:90]}: {str(e).splitlines()[0][:80]}")
                        pg.wait_for_timeout(2500)
                pg.wait_for_timeout(1000)
            _tr(f"[net4market] {len(nomi)} allegati elencati, {len(files)} scaricati")
        except Exception as e:
            _tr(f"[net4market] {type(e).__name__}: {str(e).splitlines()[0][:140]}")
        finally:
            b.close()
    return files


def browser_sintel(cig, titolo=""):
    """Sintel (Lombardia/ARIA): l'ente dà spesso solo il link alla home o alla ricerca. La ricerca pubblica ha il campo
    'Codice CIG': lo compilo come una persona, apro la procedura trovata e scarico gli allegati."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    files = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=UA, locale="it-IT", accept_downloads=True)
        pg = ctx.new_page()
        try:
            pg.goto("https://www.sintel.regione.lombardia.it/eprocdata/sintelSearch.xhtml", wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(5000)
            pg.locator("input[id$=cigCodeArca]").first.fill(cig, timeout=20000)
            pg.get_by_role("button", name="Applica").first.click(timeout=5000)
            pg.wait_for_timeout(8000)
            det = pg.locator("a[href*=auctionDetail]")
            if not det.count():       # gare a lotti o CIG non ancora indicizzato: cerco per nome e controllo che il CIG sia nella scheda
                nome = " ".join((titolo or "").split()[:7])
                _tr(f"[sintel] CIG {cig} non trovato, cerco per nome: {nome[:80]}")
                pg.goto("https://www.sintel.regione.lombardia.it/eprocdata/sintelSearch.xhtml", wait_until="domcontentloaded", timeout=60000)
                pg.wait_for_timeout(4000)
                pg.get_by_role("textbox", name="Nome procedura").first.fill(nome, timeout=20000)
                pg.get_by_role("button", name="Applica").first.click(timeout=5000)
                pg.wait_for_timeout(9000)
                hr = [x for x in dict.fromkeys(pg.locator("a[href*=auctionDetail]").evaluate_all("a => a.map(x => x.getAttribute('href'))"))][:6]
                buona = None
                for h in hr:
                    pg.goto(urljoin("https://www.sintel.regione.lombardia.it/eprocdata/", h), wait_until="domcontentloaded", timeout=60000)
                    pg.wait_for_timeout(4000)
                    if cig in pg.content() or lettori.somiglia(titolo, pg.inner_text("body")) >= .9:
                        buona = h
                        break
                _tr(f"[sintel] per nome: {len(hr)} procedure, {'trovata' if buona else 'nessuna con questo CIG'}")
                if not buona:
                    return []
            if det.count():
                href = det.first.get_attribute("href")
                pg.goto(urljoin("https://www.sintel.regione.lombardia.it/eprocdata/", href), wait_until="domcontentloaded", timeout=60000)
                pg.wait_for_timeout(5000)
                _cookie_e_sezione(pg)
                _, files = _scarica_pagina(pg, ctx, time.time())
        except Exception as e:
            _tr(f"[sintel] {type(e).__name__}: {str(e).splitlines()[0][:140]}")
        finally:
            b.close()
    return files


def roma_suaff(url):
    """Comune di Roma (SUAFF): la pagina della trasparenza legge un servizio pubblico con l'elenco dei documenti."""
    m = re.search(r"/repository/(\d+)", url)
    if not m:
        return []
    base = f"https://www.comune.roma.it/SUAFF-public/suaff-npa-public/trasparenza/{m.group(1)}"
    out, visti = [], set()
    lotti = [None]
    try:
        st, hd, body, _ = _get(f"{base}/lotto", headers={"accept": "application/json"})
        if st == 200 and body[:1] in (b"[", b"{"):
            j = json.loads(body)
            for x in (j.get("content", j) if isinstance(j, dict) else j) or []:
                if isinstance(x, dict) and x.get("id"):
                    lotti.append(x["id"])
    except Exception:
        pass
    richieste = [f"{base}/repositorydoc?page=0&size=100"]
    for lotto in lotti:
        for sez in ("Pubblicazione", "Affidamento", "Aggiudicazione", "Esecuzione"):
            richieste.append(f"{base}/repositorydoc?sezione={sez}&page=0&size=100" + (f"&idLotto={lotto}" if lotto else ""))
    for q in richieste:
        if len(out) >= MAX_FILES:
            break
        st, hd, body, _ = _get(q, headers={"accept": "application/json"})
        if st != 200 or body[:1] not in (b"{", b"["):
            continue
        j = json.loads(body)
        righe = j.get("content", j) if isinstance(j, dict) else j
        for r in righe if isinstance(righe, list) else []:
            if not isinstance(r, dict):
                continue
            nome = r.get("nomefileDownload") or r.get("nomeFile") or r.get("nome") or "documento.pdf"
            ident = r.get("idDocumentoDownload") or r.get("id")
            if ident in visti:
                continue
            visti.add(ident)
            prove = [f"{base}/repositorydoc/{ident}"] if ident else []     # come fa la pagina: GET .../repositorydoc/{id} -> file
            for u in prove:
                try:
                    st, hd, data, _ = _get(u)
                except Exception:
                    continue
                if st == 200 and data and "text/html" not in hd.get("content-type", "") and data[:1] != b"{":
                    out.append((nome, data))
                    break
    return out[:MAX_FILES]

SALTO_RE = re.compile(r"altri atti di gara|atti di gara|documentazione di gara|documenti di gara|documentazione completa|"
                      r"vai alla (procedura|gara)|link alla (procedura|gara|piattaforma)|accedi alla (procedura|gara)|"
                      r"piattaforma telematica|dettaglio (della )?(procedura|gara)", re.I)


def salto(url):
    """Pagine 'ponte' (trasparenza dell'ente, portali ANAC degli enti): un link porta alla piattaforma vera della gara."""
    try:
        st, hd, body, fu = _get(url)
    except Exception:
        return None
    if st != 200 or body[:4] == b"%PDF":
        return None
    html = body.decode("utf-8", "ignore")
    for href, testo in re.findall(r"<a[^>]+href=[\"']([^\"'#][^\"']*)[\"'][^>]*>(.*?)</a>", html, re.I | re.S):
        t = re.sub(r"<[^>]+>|\s+", " ", testo).strip()
        u = urljoin(fu, unescape(href))
        if SALTO_RE.search(t) and u.startswith("http") and urlparse(u).netloc != urlparse(fu).netloc \
                and "anticorruzione.it" not in u:
            return u
    return None


DPA_RIFIUTO = [False]


def digitalpa_pubblicazioni(url):
    """DigitalPA / acquistitelematici: bando, disciplinare e progetto non stanno nella pagina della gara ma nella scheda
    "Pubblicazioni" (/tender/publications/<id>), dentro l'elenco <dms-tender-fe-list docs="..."> in base64.
    Ogni documento si scarica da /tender/documenti/<id>/<nome file>?dmsDoc=true, come fa il pulsante della pagina."""
    m = re.match(r"(https?://[^/]+)/tender/(?:publications/)?(\d+)", url)
    if not m:
        return []
    radice, ide = m.group(1), m.group(2)
    st, hd, body, fin = _get(f"{radice}/tender/publications/{ide}")
    # 28/12/2026: ai programmi questi siti rispondono, per ogni indirizzo (anche robots.txt), con una paginetta finta "200 OK" di 674 caratteri.
    # È un rifiuto: non si aggira e non ci si traveste. Lo segno, così la gara risulta "bloccata" e si passa al sito dell'ente.
    DPA_RIFIUTO[0] = len(body) < 1500 and b"<title>OK</title>" in body and b"200 OK" in body
    mm = re.search(rb'<dms-tender-fe-list[^>]*?\bdocs=["\']([A-Za-z0-9+/=]+)', body)
    print(f"[digitalpa] pubblicazioni {ide}: http {st}, {len(body)} byte, elenco {'sì' if mm else 'no'} ({fin[:80]})", file=sys.stderr)
    if not mm:
        return []
    import base64
    docs = json.loads(base64.b64decode(mm.group(1)))
    files, links = [], []
    for d in docs:
        nome = ((d.get("file") or {}).get("filename")) or (((d.get("workingRevision") or {}).get("file") or {}).get("filename"))
        if not nome or ((d.get("file") or {}).get("size") or 0) > MAX_ARCH:
            continue
        u = f"{radice}/tender/documenti/{d['id']}/{urllib.parse.quote(nome)}?dmsDoc=true"
        links.append(u)
        try:
            st, hd, b, _ = _get(u)
            if st == 200 and b:
                files.append((nome, b))
        except Exception as e:
            print(f"[digitalpa] {nome} non scaricato: {e!r}"[:160], file=sys.stderr)
    lettori.ELENCATI[:] = list(dict.fromkeys(lettori.ELENCATI + links))
    print(f"[digitalpa] {len(docs)} documenti pubblicati, {len(files)} scaricati: " + ", ".join(n for n, _ in files)[:300], file=sys.stderr)
    return files


PAGINA_TESTO = [None]     # testo della pagina della gara: comunicazioni, rettifiche, chiarimenti, scadenze precedenti
STATO_PORTALE = [None]     # "In corso", "Conclusa - Annullata/revocata ...", "Aggiudicata"... come lo scrive la pagina della gara
MESI = {m: i + 1 for i, m in enumerate(["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
                                        "settembre", "ottobre", "novembre", "dicembre"])}


def scadenza_portale(url):
    """Scadenza dell'offerta come la scrive ADESSO la pagina della gara (comprese proroghe e rettifiche).
    Solo etichette esplicite ("Data scadenza : 28/12/2026 entro le 08:30", "Data scadenza: 20 dicembre 2026 23:59"):
    se non c'è un'etichetta chiara si restituisce None e vale la data ANAC."""
    st, hd, body, _ = _get(url)
    if st != 200 or "html" not in hd.get("content-type", ""):
        return None
    t = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", body.decode("utf-8", "ignore"))))
    PAGINA_TESTO[0] = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ",
                                                                                   body.decode("utf-8", "ignore")))))
    st_m = re.search(r"\bStato (?:della )?procedura\s*:?\s*(Revocat[oa]|Annullat[oa]|Aggiudicat[oa]|Sospes[oa]|Desert[oa]|Chius[oa]|In corso|Pubblicat[oa]|Apert[oa])", t, re.I) or \
        re.search(r"\b(?:BANDO|GARA|PROCEDURA|AVVISO) (REVOCAT[OA]|ANNULLAT[OA])\b", t) or \
        re.search(r"\bStato\s*:\s*([^:]{3,90}?)(?=\s+(?:Riferimento|Centro di costo|Data|Lotti|Termine|Importo|CIG|Tipologia)\b|$)", t)
    if not st_m:      # TuttoGare/ASMECOMM: lo stato è un'etichetta senza "Stato:" subito dopo "Dettaglio" (es. "Dettaglio Annullato Gara #128500")
        st_m = re.search(r"\bDettaglio\s+(Annullat[oa]|Revocat[oa]|Aggiudicat[oa]|Sospes[oa]|Desert[oa]|Conclus[oa]|Scadut[oa]|"
                         r"Chius[oa]|In corso|Aperta|Attiva)\b", t)
    if not st_m:      # ultima rete: una gara annullata/revocata scritta in chiaro sulla pagina non deve mai passare come aperta
        st_m = re.search(r"\b(?:procedura|gara)\s+(?:è\s+stata\s+)?(annullata|revocata)\b", t, re.I)
    STATO_PORTALE[0] = st_m.group(1).strip() if st_m else None
    m = re.search(r"(?:(?:Data (?:di )?scadenza|Termine (?:ultimo )?(?:di |per la )?presentazione (?:delle )?offert[ae])\s*:\s*|Scadenza presentazione\s+)"
                  r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?:\s*(?:entro le|ore|alle ore|-)?\s*(\d{1,2})[:.](\d{2}))?", t, re.I)
    if m:
        g_, me, a_, h, mi = m.groups()
    else:
        m = re.search(r"Data (?:di )?scadenza\s*:\s*(\d{1,2}) (" + "|".join(MESI) + r") (\d{4})(?:\s+(\d{1,2}):(\d{2}))?", t, re.I)
        if not m:
            return None
        g_, me, a_, h, mi = m.groups()
        me = MESI[me.lower()]
    try:
        from zoneinfo import ZoneInfo
        d = datetime(int(a_), int(me), int(g_), int(h or 23), int(mi or 59), tzinfo=ZoneInfo("Europe/Rome"))
        return d.isoformat()
    except ValueError:
        return None


def gara(cig, url, titolo="", _profondo=0):
    esito, metodo, files = _gara(cig, url, titolo)
    if "acquistitelematici.it/tender/" in url:          # DigitalPA: aggiungo la scheda "Pubblicazioni" (bando, disciplinare, progetto)
        try:
            pub = digitalpa_pubblicazioni(url)
            if pub:
                files = list(files) + pub
                esito, metodo = "ok", metodo + "+pubblicazioni"
        except Exception as e:
            print(f"[digitalpa] pubblicazioni non lette: {e!r}"[:160], file=sys.stderr)
        if esito != "ok" and DPA_RIFIUTO[0]:
            esito = "bloccata (la piattaforma non risponde ai programmi)"
    if esito != "ok" and not _profondo and not esito.startswith("documenti riservati"):
        u = salto(url)
        if u:
            e2, m2, f2 = gara(cig, u, titolo, 1)
            if e2 == "ok":
                return e2, "ponte/" + m2, f2
    return esito, metodo, files


def _gara(cig, url, titolo=""):
    """Scarica i documenti di una gara. Restituisce (esito, metodo, files)."""
    metodo = "diretto"
    if "sintel.regione.lombardia.it" in url or re.search(r"ariaspa\.it/?($|wps|\?)", url):
        fl = browser_sintel(cig, titolo)
        if fl:
            return "ok", "browser-sintel", fl
        if "auctionDetail" not in url:
            return "nessun file trovato", "browser-sintel", []
    m = re.search(r"sardegnacat\.regione\.sardegna\.it/.*?\bID=(\d+)", url, re.I)
    if m:     # SardegnaCAT: la scheda vera della gara sta nel portale gare
        url = ("https://sardegnacat.regione.sardegna.it/portalegare/index.php/bandi?getdettaglio=yes&bando="
               f"{m.group(1)}&tipobando=Bando&RicQ=YES&VisQ=SI&tipoDoc=BANDO_GARA_PORTALE&xslt=XSLT_BANDO_GARA_PORTALE")
    if "comune.roma.it/SUAFF-public" in url:
        fl = roma_suaff(url)
        if fl:
            return "ok", "api-roma", fl
        try:      # la gara vera sta sulla piattaforma telematica del Comune (TuttoGare): l'id è nella scheda
            m = re.search(r"/repository/(\d+)", url)
            st, hd, body, _ = _get(f"https://www.comune.roma.it/SUAFF-public/suaff-npa-public/trasparenza/{m.group(1)}",
                                   headers={"accept": "application/json"})
            ide = json.loads(body).get("idEproc") if st == 200 and body[:1] == b"{" else None
            if ide:
                e2, m2, f2 = _gara(cig, f"https://appalti.comune.roma.it/gare/dettaglio.php?codice={ide}", titolo)
                if e2 == "ok" or e2.startswith("documenti riservati"):
                    return e2, "roma-tuttogare/" + m2, f2
        except Exception:
            pass
        try:      # procedura negoziata senza bando: il Comune non pubblica i documenti (vanno solo agli invitati)
            m = re.search(r"/repository/(\d+)", url)
            st, hd, body, _ = _get(f"https://www.comune.roma.it/SUAFF-public/suaff-npa-public/trasparenza/{m.group(1)}/lotto",
                                   headers={"accept": "application/json"})
            if re.search(rb"senza (previa )?pubblicazione", body, re.I):
                return "documenti riservati agli invitati", "api-roma", []
        except Exception:
            pass
        return "nessun file trovato", "api-roma", []
    if "albofornitori.it/alboeproc/" in url:
        fl = browser_net4market(url, cig, titolo)
        return ("ok" if fl else "nessun file trovato"), "browser-net4market", fl
    if "acquistinretepa.it" in url and re.search(r"/bandi/|idBando=", url):
        fl = browser_mepa(url)
        if fl:
            return "ok", "browser-mepa", fl
        lettori.ELENCATI.clear(); NON_SCESI.clear()
        if "/negoziata/" in url and any("Homepage" in x for x in TRACCIA):      # il sito rimanda alla pagina iniziale: gara a inviti
            return "documenti riservati agli invitati", "browser-mepa", []
    if "start.toscana.it" in url:
        try:
            fl = [(e[1], e[2]) for e in lettori.start_toscana(url, _get) if e[0] == "file"]
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return f"bloccata (START non raggiungibile: {type(e).__name__})", "api-start", []   # dall'estero: ci pensa il server italiano
        except Exception:
            fl = []
        if fl:
            return "ok", "api-start", fl
        fl = browser_start(url)
        return ("ok" if fl else "nessun file trovato"), "browser-start", fl
    try:
        elementi = lettori.trova(url, cig, titolo, _get)
    except lettori.Riservata:
        return "documenti riservati agli invitati", metodo, []
    except Exception as e:      # risposta negata o certificato che urllib non sa verificare: Chrome (come una persona)
        motivo = str(e) if isinstance(e, PermissionError) else type(e).__name__
        _, fl = browser_scarica(url, cig, titolo)
        if fl:
            return "ok", "browser", fl[:MAX_FILES]
        testo = str(e).lower()
        if "503" in testo or "502" in testo or "timed out" in testo or "timeout" in testo or "connection reset" in testo:
            return "sito non raggiungibile ora (riprovo)", metodo, []   # temporaneo: lo riprende la riprova dei 7 giorni
        if "certificate" in testo:
            return "sito con certificato non valido", metodo, []        # scaduto/self-signed: non si forza la verifica TLS
        return f"bloccata ({motivo})", metodo, []
    if lettori.PASSI:
        _tr("[sito] pagine visitate: " + " | ".join(x[-70:] for x in lettori.PASSI))
    if not elementi:
        links, fl = browser_scarica(url, cig, titolo)
        metodo = "browser"
        if fl:
            return "ok", metodo, fl[:MAX_FILES]
        elementi = [("url", x) for x in links]
    if not elementi:
        return "nessun file trovato", metodo, []
    files, t0 = [], time.time()
    # link a cartelle cloud messi direttamente nella pagina della gara (es. "Progetto esecutivo" -> Nextcloud della Provincia)
    PAGINA_CLOUD[:] = [el[1] for el in elementi if el[0] != "file" and CONDIVISI.match(el[1] or "")]
    # REGOLA: si scaricano TUTTI i documenti. Quelli che non scendono si riprovano alla fine; se restano fuori si scrive quali sono e perché
    da_fare = sorted(elementi, key=_priorita)
    vuoti = 0              # pagine di fila che non sono file: elenchi generici con centinaia di link (menu, altre gare) non si percorrono tutti
    for giro in (1, 2):
        rimasti = []
        for el in da_fare:
            if vuoti >= 40:
                break
            if len(files) >= MAX_FILES or time.time() - t0 > 3300:
                rimasti.append((el, "tempo finito"))
                continue
            if el[0] == "file":
                files.append((el[1], el[2]))
                continue
            try:
                st, hd, data, _ = _get(el[1])
                if st != 200:
                    vuoti += 1
                    if st in (404, 410):
                        continue                        # il documento non c'è più: riprovare non serve
                    rimasti.append((el, f"il sito risponde {st}"))
                    continue
                if "text/html" in hd.get("content-type", "") and data[:4] != b"%PDF":
                    vuoti += 1
                    continue
                vuoti = 0
                files.append((nome_file(el[1], hd), data))
            except Exception as e:
                rimasti.append((el, str(e)[:90] or type(e).__name__))
        da_fare = [x for x, _ in rimasti]
        if not da_fare or not files or giro == 2:
            break
        time.sleep(8)
    if files:
        NON_SCESI[:] = [f"{_nome_link(x[1])}: {m}" for x, m in rimasti][:60]
    if not files and metodo == "diretto":     # i link c'erano ma non danno file: riprovo come una persona, nel browser
        _, fl = browser_scarica(url, cig, titolo)
        if fl:
            return "ok", "browser", fl[:MAX_FILES]
    return ("ok" if files else "link senza file"), metodo, files


UTILI = (".pdf", ".p7m", ".doc", ".docx", ".rtf", ".odt", ".xls", ".xlsx", ".ods", ".txt", ".zip", ".7z", ".rar")     # REGOLA IMPERATIVA: anche Excel e testo
# negli archivi di progetto: niente tavole grafiche (lente da leggere e inutili per il resoconto)
GRAFICI = re.compile(r"(^|[\W_])(planimetri|pianta|piante|sezion|prospett|particolar|grafic|render|foto|dwg|layout|schema|"
                     r"inquadrament|rilievo|stralci|ortofoto|corografi|profil|carpenteri|armatur)", re.I)
# "TAV_A12 QUADRO ECONOMICO", "TAV_A15 CSA NORME GENERALI": numerati come tavole ma sono documenti scritti, si leggono
SCRITTI = re.compile(r"comput|prezz|stima|capitolat|\bcsa\b|relazion|quadro.?econ|\bqte?\b|psc|sicurezza|manutenzion|"
                     r"cronoprogramm|disciplinar|schema.?di.?contratt|norme|incidenza|manodopera|analisi|verific|validazion", re.I)


def _utile(nome):
    """REGOLA IMPERATIVA: ogni documento della gara si legge, tavole grafiche comprese (solo il formato decide)."""
    return os.path.basename(nome).lower().endswith(UTILI)


def _grafico(nome):
    b = os.path.basename(nome)
    return bool(GRAFICI.search(b)) and not SCRITTI.search(b)


def sbusta_p7m(data):
    """Contenuto di un file firmato digitalmente (CAdES .p7m), o b"" se non si apre."""
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(data)
    try:
        for forma in ("DER", "PEM"):
            for cmd in ("cms", "smime"):
                r = subprocess.run(["openssl", cmd, "-verify", "-noverify", "-inform", forma, "-in", f.name],
                                   capture_output=True, timeout=120)
                if r.stdout:
                    return r.stdout
    except Exception:
        pass
    finally:
        os.unlink(f.name)
    return b""


NON_SCESI = []     # documenti elencati sulla pagina e non scaricati: "nome: motivo"


def _nome_link(u):
    q = parse_qs(urlparse(u).query)
    try:
        return base64.b64decode(q["filename"][0]).decode("utf-8", "ignore") if "filename" in q else unquote(os.path.basename(urlparse(u).path))[:90]
    except Exception:
        return u[:90]


NON_LETTI = []     # file dentro gli archivi non letti (tavole grafiche, formati non testuali): finiscono nel registro


def espandi(files, livello=0):
    """Apre gli archivi (zip, 7z, rar) e restituisce i singoli documenti, con il nome 'archivio/percorso/file'.
    Così computo metrico, elenco prezzi e stima manodopera dentro lo ZIP del progetto vengono riconosciuti."""
    out = []
    for nome, data in files:
        n = nome.lower()
        arch = None
        # archivio firmato digitalmente (progetto.zip.p7m, elaborati.rar.p7m): tolgo la busta della firma e apro l'archivio
        if (n.endswith(".p7m") or data[:2] == b"\x30\x80") and re.search(r"\.(zip|rar|7z)\.p7m$", n) or (
                n.endswith(".p7m") and len(data) > 3_000_000):
            interno = sbusta_p7m(data)
            if interno[:2] == b"PK" or interno[:4] == b"Rar!" or interno[:6] == b"7z\xbc\xaf\x27\x1c":
                nome, data = re.sub(r"\.p7m$", "", nome, flags=re.I), interno
                n = nome.lower()
        if data[:2] == b"PK" and not n.endswith((".docx", ".xlsx", ".odt", ".ods")):
            arch = "zip"
        elif data[:6] == b"7z\xbc\xaf\x27\x1c" or n.endswith(".7z"):
            arch = "7z"
        elif data[:4] == b"Rar!" or n.endswith(".rar"):
            arch = "rar"
        if not arch or livello > 4:       # tuttogare: "scarica tutto".zip > P.E.zip > progetto.rar > ...
            out.append((nome, data))
            continue
        interni = []
        try:
            if arch == "zip":
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    for i in sorted(z.infolist(), key=lambda i: _grafico(i.filename)):     # prima i documenti scritti, poi le tavole
                        lim = MAX_ARCH if i.filename.lower().endswith((".zip", ".7z", ".rar")) else MAX_FILE
                        if not i.is_dir() and i.file_size < lim and _utile(i.filename) and len(interni) < 2000:
                            interni.append((i.filename, z.read(i)))
                        elif not i.is_dir():
                            NON_LETTI.append(f"{os.path.basename(nome)}/{i.filename}")
            else:
                with tempfile.TemporaryDirectory() as d:
                    a = os.path.join(d, "a." + arch)
                    open(a, "wb").write(data)
                    subprocess.run(["7z", "x", "-y", f"-o{d}/x", a], capture_output=True, timeout=1500)
                    if arch == "rar" and not any(fs for _, _, fs in os.walk(f"{d}/x")):     # il 7z di Ubuntu non apre i RAR
                        for cmd in (["7zz", "x", "-y", f"-o{d}/x", a], ["unrar", "x", "-o+", a, f"{d}/x/"],
                                    ["unar", "-f", "-o", f"{d}/x", a], ["bsdtar", "-xf", a, "-C", f"{d}/x"]):
                            try:
                                os.makedirs(f"{d}/x", exist_ok=True)
                                subprocess.run(cmd, capture_output=True, timeout=1500)
                            except FileNotFoundError:
                                continue
                            if any(fs for _, _, fs in os.walk(f"{d}/x")):
                                break
                        else:
                            print(f"[rar] non riesco ad aprire {nome[:80]} ({len(data)//1024} KB)", file=sys.stderr)
                    tutti = sorted(((root, f) for root, _, fs in os.walk(f"{d}/x") for f in fs), key=lambda rf: _grafico(rf[1]))
                    for root, f in tutti:
                            p = os.path.join(root, f)
                            if _utile(f) and len(interni) < 2000 and os.path.getsize(p) < (MAX_ARCH if f.lower().endswith((".zip", ".7z", ".rar")) else MAX_FILE):
                                interni.append((os.path.relpath(p, f"{d}/x"), open(p, "rb").read()))
                            else:
                                NON_LETTI.append(f"{os.path.basename(nome)}/{os.path.relpath(p, f'{d}/x')}")
        except Exception as e:
            print(f"[rar] archivio {nome[:80]} non aperto: {e!r}"[:200], file=sys.stderr)
            out.append((nome, data))
            continue
        base = os.path.basename(nome)
        out += espandi([(f"{base}/{x}", b) for x, b in interni], livello + 1)
    return out


def _originali(files, cig):
    """Moduli da compilare nel loro formato originale (Word, XML del DGUE): solo per i CIG scritti in richieste/originali.txt."""
    try:
        if cig not in open("richieste/originali.txt", encoding="utf-8").read().split():
            return
        for nome, data in files:
            if nome.lower().endswith((".doc", ".docx", ".odt", ".rtf", ".xml")) or re.search(r"dgue", nome, re.I):
                os.makedirs(f"originali/{cig}", exist_ok=True)
                open(f"originali/{cig}/" + re.sub(r"[^\w.() -]+", "_", nome)[-120:], "wb").write(data)
    except Exception as e:
        print(f"[originali] {cig}: {e!r}"[:160], file=sys.stderr)


def salva_gara(files, cart):
    """Estrae i testi e salva testi.json.gz nella cartella della gara. Restituisce l'elenco dei documenti."""
    os.makedirs(cart, exist_ok=True)
    # mai perdere documenti già letti: se un nuovo giro ne scarica meno (portale lento, link cambiati) tengo anche i vecchi
    vecchi, vecchi_c = [], []
    for nomef, lista in (("testi.json.gz", vecchi), ("computo.json.gz", vecchi_c)):
        try:
            lista += json.load(gzip.open(f"{cart}/{nomef}", "rt"))
        except Exception:
            pass
    docs = []
    files = espandi(files)
    _originali(files, os.path.basename(cart.rstrip("/")))
    for nome, data in files:
        try:
            formato, testo = testo_da(nome, data)
        except Exception:
            formato, testo = "errore", ""
        docs.append({"nome": nome[:150], "tipo": tipo_da_testo(tipo_doc(nome), testo), "formato": formato,
                     "kb": len(data) // 1024, "caratteri": len(testo), "testo": testo})
    # lo stesso file scansionato può dare più o meno testo da un giro all'altro (tempo dell'OCR): si tiene la lettura migliore
    prima = {x["nome"]: x for x in vecchi if x.get("nome")}
    for x in docs:
        v = prima.get(x["nome"])
        if not v or v.get("doppio") or v.get("kb") != x["kb"] or "PAGINA DELLA GARA" in x["nome"]:
            continue
        a, b = set(re.findall(r"\w+", x["testo"].lower())), set(re.findall(r"\w+", (v.get("testo") or "").lower()))
        nuove = a - b
        if len(b) > 30 and len(a) < len(b) and (len(a) < 0.7 * len(b) or (len(nuove) <= 0.01 * len(b) and not any(c.isdigit() for w in nuove for c in w))):
            print(f"[salva] {x['nome'][-60:]}: tengo la lettura precedente ({len(b)} parole contro {len(a)})", file=sys.stderr)
            x["testo"], x["caratteri"] = v["testo"], len(v["testo"])
    docs.sort(key=lambda x: PRIORITA.index(x["tipo"]))
    # computo metrico ed elenco prezzi: testo intero a parte (servono all'analisi del margine)
    comp = [{"nome": x["nome"], "tipo": x["tipo"], "testo": x["testo"][:3_000_000]} for x in docs
            if x["tipo"] in ("computo", "elenco_prezzi") or re.search(r"manodopera|quadro.?econ", x["nome"], re.I)]
    nomi_c = {os.path.basename(x["nome"]) for x in comp}
    comp += [x for x in vecchi_c if os.path.basename(x["nome"]) not in nomi_c]
    if comp:
        with gzip.open(f"{cart}/computo.json.gz", "wt", encoding="utf-8") as f:
            json.dump(comp, f, ensure_ascii=False)
    # stesso testo due volte (file firmato .p7m e copia in chiaro): lo tengo una volta sola
    visti = set()
    for x in docs:
        h = hash(x["testo"][:5000]) if len(x["testo"]) > 200 else None
        if h in visti:
            x["testo"], x["doppio"] = "", True
        elif h:
            visti.add(h)
    # budget per tipo: i documenti di gara interi, poi relazione e capitolato, il resto si divide quel che avanza
    TETTO = {"disciplinare": 2_000_000, "lettera_invito": 2_000_000, "bando": 2_000_000, "avviso": 1_000_000,
             "relazione": 1_500_000, "capitolato": 1_500_000}     # interi: sono i documenti che si leggono per il cliente
    budget = MAX_TESTO
    quota = [0] * len(docs)
    for i, x in enumerate(docs):
        if x["tipo"] in TETTO:
            quota[i] = min(len(x["testo"]), budget)     # interi: il TETTO conta solo come priorità, mai come taglio
            budget -= quota[i]
    # dal più corto al più lungo: la divisione del budget non taglia mai un documento grande se la gara sta nel totale
    resto = sorted((i for i, x in enumerate(docs) if x["tipo"] not in TETTO and x["testo"]), key=lambda i: len(docs[i]["testo"]))
    for n, i in enumerate(resto):
        quota[i] = min(len(docs[i]["testo"]), budget // max(1, len(resto) - n))     # REGOLA: ogni documento si salva intero
        budget -= quota[i]
    out = []
    for i, x in enumerate(docs):
        out.append({**x, "testo": x.pop("testo")[:quota[i]]})
    nomi = {os.path.basename(x["nome"]) for x in out}
    tenuti = [x for x in vecchi if os.path.basename(x["nome"]) not in nomi]
    if tenuti:
        print(f"[salva] tengo {len(tenuti)} documenti già letti che questo giro non ha riscaricato", file=sys.stderr)
    with gzip.open(f"{cart}/testi.json.gz", "wt", encoding="utf-8") as f:
        json.dump(out + tenuti, f, ensure_ascii=False)
    return docs + tenuti


CONDIVISI = re.compile(r"https?://[^\s\"'<>]+/files/public/link/(?:access|download)/[A-Za-z0-9]{12,}|https?://[^\s\"'<>]*?(?:/index\.php)?/s/[A-Za-z0-9]{8,}|https?://(?:www\.)?dropbox\.com/[^\s\"'<>]+|"
                       r"https?://drive\.google\.com/[^\s\"'<>]+|https?://(?:[\w-]+\.)?sharepoint\.com/[^\s\"'<>]+", re.I)


PAGINA_CLOUD = []


def cloud_diretto(u):
    """URL di download diretto di un link di condivisione cloud (Carbonio, Nextcloud/ownCloud, Dropbox, Google Drive)."""
    u = u.rstrip(".,;)")
    if "/files/public/link/access/" in u or "/files/public/link/download/" in u:   # webmail Carbonio dell'ente
        return u
    if "/s/" in u and "drive.google" not in u:            # Nextcloud / ownCloud: cartella o file condiviso
        return u.split("?")[0].rstrip("/") + "/download"
    if "dropbox.com" in u:
        return re.sub(r"([?&])dl=0", r"\1dl=1", u) if "dl=" in u else u + ("&" if "?" in u else "?") + "dl=1"
    if "drive.google.com" in u and "/folders/" in u:
        m = re.search(r"/folders/([\w-]{20,})", u)
        return f"https://drive.google.com/embeddedfolderview?id={m.group(1)}" if m else None
    if "drive.google.com" in u:
        m = re.search(r"/d/([\w-]{20,})|id=([\w-]{20,})", u)
        return f"https://drive.usercontent.google.com/download?export=download&confirm=t&id={m.group(1) or m.group(2)}" if m else None
    return None


def unisci_link(t):
    """Link cloud spezzati a fine riga nei PDF ("...com/drive/folders/\\n1VV-zZ...", "...all-RV04-Progetto-\\nesecutivo.zip?rlkey=...")."""
    for _ in range(8):
        n = re.sub(r"(https?://(?:www\.)?(?:dropbox\.com|drive\.google\.com|[\w-]+\.sharepoint\.com)/[^\s\"'<>]*[-/=&?_%])[ \t]*\n\s*([\w%][^\s\"'<>]{3,})", r"\1\2", t)
        # pagine dell'ente con l'indirizzo lungo spezzato dopo un trattino (ASL Avezzano, 25/12/2026: "...nuovo-ospedale-di-\navezzano-aq-...")
        n = re.sub(r"(https?://[^\s\"'<>]{30,}-)[ \t]*\n[ \t]*([a-z0-9][^\s\"'<>]{3,})", r"\1\2", n)
        if n == t:
            break
        t = n
    return t


# Pagine che chiedono di dimostrare di essere una persona: il programma non le aggira. Lo si dice nella scheda, con il link da aprire a mano.
ROBOT = re.compile(r"i am not a robot|non sono un robot|authentic user check|g-recaptcha|hcaptcha|cf-challenge|verify you are human", re.I)
VERIFICA_MANUALE = []


def link_esterni(files, anche_pagine=True):
    """Il progetto è spesso su un cloud dell'ente (Nextcloud/ownCloud, Google Drive, Dropbox) indicato in un PDF:
    trova quei link nei documenti piccoli e restituisce gli URL di download diretto."""
    out = []
    for nome, data in files:
        if len(data) > 30_000_000 or not (data[:4] == b"%PDF" or nome.lower().endswith(
                (".pdf", ".p7m", ".txt", ".html", ".docx", ".doc", ".odt", ".rtf"))):
            continue
        try:
            _, t = testo_da(nome, data)
        except Exception:
            continue
        if data[:2] == b"PK":     # Word/OpenOffice: i link cliccabili stanno anche nelle relazioni del documento
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    for x in z.namelist():
                        if x.endswith(".rels") or x == "content.xml":
                            t += "\n" + " ".join("progetto " + h for h in re.findall(r'(?:Target|xlink:href)="(https?://[^"]+)"', z.read(x).decode("utf-8", "ignore")))
            except Exception:
                pass
        # link spezzati su due righe nel PDF ("...access/pev7QtLP2Q\n   k0UEslgjz2TU6ew...")
        t = re.sub(r"(/files/public/link/(?:access|download)/[A-Za-z0-9]+)\s*\n\s*([A-Za-z0-9]{8,})", r"\1\2", t)
        t = unisci_link(t)
        out += [m.group(0) for m in re.finditer(r"https?://[^\s\"'<>/]+/share/[A-Za-z0-9_-]{6,}", t)]
        for u in CONDIVISI.findall(t.replace("\n", " ")):
            d = cloud_diretto(u)
            if d:
                out.append(d)
        for u in (PAGINE_PROGETTO.findall(t.replace("\n", " ")) if anche_pagine else []):
            u = (u[1] if isinstance(u, tuple) else u).rstrip(".,;)»”\"'")
            pu = urlparse(u)
            # niente home page, link troncati a fine riga ("...atti-") o pagine di regole della piattaforma
            if (not ESCLUSI.search(u) and not CONDIVISI.match(u) and len(pu.path.strip("/")) > 3 and not u.endswith(("-", "_", "="))
                    and not re.search(r"norme|regolament|manual|istruzion|registrazion|login", pu.path, re.I)):
                out.append(u)
    return list(dict.fromkeys(out))     # tutti i link: nessuno si lascia indietro


# "gli elaborati progettuali sono disponibili al link https://..." / "https://... (progetto esecutivo)"
PAGINE_PROGETTO = re.compile(r"(?:progett|elaborat|documentazione\s+(?:tecnica|di\s+gara|progettual)|comput|allegati\s+tecnici)"
                             r"[^.\n]{0,220}?(https?://[^\s\"'<>]+)", re.I)
ESCLUSI = re.compile(r"normattiva|gazzettaufficiale|eur-lex|anticorruzione|anac\.|pec\.|mailto:|garanteprivacy|agid|mit\.gov\.it/?$|"
                     r"acquistinretepa|mepa|\.gov\.it/?$|/privacy|cookie|google\.com/maps|youtube|facebook|linkedin", re.I)


def pagina_con_file(u, html_txt, max_file=12):
    """Una pagina dell'ente (albo, amministrazione trasparente, sito del progetto) che elenca i file:
    scarica prima computo, prezzi, capitolato, relazioni e archivi di progetto."""
    if "embeddedfolderview" in u:      # cartella pubblica di Google Drive: file (e sottocartelle) con il loro nome
        links = []
        for fid, nome in re.findall(r'href="https://drive\.google\.com/file/d/([\w-]{20,})[^"]*"[^>]*>.*?flip-entry-title">([^<]+)<', html_txt, re.S):
            links.append((nome, f"https://drive.usercontent.google.com/download?export=download&confirm=t&id={fid}"))
        for sid in re.findall(r'href="https://drive\.google\.com/drive/folders/([\w-]{20,})', html_txt)[:6]:
            try:
                sub = urllib.request.urlopen(urllib.request.Request(f"https://drive.google.com/embeddedfolderview?id={sid}",
                                                                    headers={"user-agent": UA}), timeout=60).read().decode("utf-8", "ignore")
                for fid, nome in re.findall(r'href="https://drive\.google\.com/file/d/([\w-]{20,})[^"]*"[^>]*>.*?flip-entry-title">([^<]+)<', sub, re.S):
                    links.append((nome, f"https://drive.usercontent.google.com/download?export=download&confirm=t&id={fid}"))
            except Exception:
                pass
        links.sort(key=lambda x: _priorita(x[0]))
        files = []
        for nome, l in links:
            try:
                _, b = scarica_esterno(l)
                if b[:4] in (b"%PDF", b"Rar!") or b[:2] == b"PK" or b[:4] == b"\xd0\xcf\x11\xe0" or b[:1] == b"0":
                    files.append((unescape(nome), b))
            except Exception:
                continue
        return files
    blocco = _blocco_gara(html_txt)
    if blocco is html_txt and len(lettori.link_file(html_txt, u)) > 30:
        # pagina con molte procedure in cui questa gara non si riconosce: non si mescolano documenti di altre gare
        print(f"[cloud] {u[:90]}: gara non riconosciuta in una pagina con molti file, da vedere a mano", file=sys.stderr)
        NON_LETTI.append(f"pagina-ente/{u}")
        return []
    files = []
    for sh in dict.fromkeys(re.findall(r'href="(https?://[^"]+/share/[A-Za-z0-9_-]{6,})"', blocco)):     # cartella File Browser
        files += filebrowser(unescape(sh))
    for sh in dict.fromkeys(CONDIVISI.findall(blocco)):                                                     # Nextcloud, Drive, Dropbox...
        d = cloud_diretto(unescape(sh))
        if d:
            try:
                n, b = scarica_esterno(d)
                if b[:4] in (b"%PDF", b"Rar!") or b[:2] == b"PK" or b[:6] == b"7z\xbc\xaf\x27\x1c":
                    files.append((n, b))
            except Exception:
                pass
    links = sorted(lettori.link_file(blocco, u), key=_priorita)
    for l in links:
        try:
            n, b = scarica_esterno(l)
            if b[:4] in (b"%PDF", b"Rar!") or b[:2] == b"PK" or b[:4] == b"\xd0\xcf\x11\xe0" or b[:1] == b"0":
                if n.startswith("progetto_esterno"):
                    n = unquote(l.split("?")[0].rstrip("/").split("/")[-1]) or n
                files.append((n, b))
        except Exception:
            continue
    return files


FILEBROWSER = re.compile(r"(https?://[^/\s\"'<>]+)/share/([A-Za-z0-9_-]{6,})(?:[/?#][^\s\"'<>]*)?$")
_TITOLO = [""]


def filebrowser(u):
    """Cartella condivisa con File Browser (filebrowser.org, es. cloud.comune.cortona.ar.it:9091/share/<id>):
    elenco completo via /api/public/share, download di OGNI file via /api/public/dl. Nessun limite al numero di file."""
    m = FILEBROWSER.match(u.rstrip(".,;)"))
    if not m:
        return []
    radice, h = m.groups()
    files, coda = [], [""]
    while coda:
        path = coda.pop(0)
        try:
            x = json.loads(urllib.request.urlopen(urllib.request.Request(
                f"{radice}/api/public/share/{h}{path}", headers={"user-agent": UA}), timeout=60).read())
        except Exception as e:
            print(f"[filebrowser] elenco {path or '/'} non letto: {e!r}"[:200], file=sys.stderr)
            continue
        for it in x.get("items") or []:
            sub = f"{path}/{urllib.parse.quote(it['name'])}"
            if it.get("isDir"):
                coda.append(sub)
            elif it.get("size", 0) < MAX_FILE:
                try:
                    b = urllib.request.urlopen(urllib.request.Request(f"{radice}/api/public/dl/{h}{sub}",
                                                                      headers={"user-agent": UA}), timeout=300).read()
                    files.append((urllib.parse.unquote(sub).lstrip("/"), b))
                except Exception as e:
                    print(f"[filebrowser] {it['name'][:60]} non scaricato: {e!r}"[:200], file=sys.stderr)
                    NON_LETTI.append(f"filebrowser/{urllib.parse.unquote(sub)}")
            else:
                NON_LETTI.append(f"filebrowser/{urllib.parse.unquote(sub)}")
    print(f"[filebrowser] {u[:80]}: {len(files)} file scaricati", file=sys.stderr)
    return files


def _blocco_gara(html_txt):
    """Pagina dell'ente con più procedure: tiene solo il pezzo che parla di QUESTA gara (parole del titolo)."""
    generiche = {"comune", "provincia", "procedura", "aperta", "negoziata", "lavori", "affidamento", "servizi", "realizzazione",
                 "intervento", "interventi", "progetto", "esecutivo", "gestita", "sistema", "telematico", "interamente"}
    parole = [w for w in dict.fromkeys(re.findall(r"[a-zà-ù]{6,}", (_TITOLO[0] or "").lower())) if w not in generiche][:10]
    if len(parole) < 2:
        return html_txt
    testo = html_txt.lower()
    presenti = [w for w in parole if w in testo]
    if not presenti:
        return html_txt
    ancora = min(presenti, key=testo.count)          # la parola più rara del titolo nella pagina
    migliore, pos = 0, -1
    for m in re.finditer(re.escape(ancora), testo):
        fin = testo[max(0, m.start() - 1500):m.start() + 4000]
        n = sum(w in fin for w in parole)
        if n > migliore:
            migliore, pos = n, m.start()
    if pos < 0 or migliore < max(2, len(parole) // 2):
        return html_txt
    blocco = html_txt[pos:pos + 3000]
    # si ferma dove comincia la procedura successiva della stessa pagina
    m = re.search(r"<p>\s*(?:PROCEDURA|AFFIDAMENTO|AVVISO|BANDO|GARA)\b|<h[1-6]", blocco[200:], re.I)
    return blocco[:200 + m.start()] if m else blocco     # dal titolo della gara in giù: i link di questa procedura


def carbonio(u, max_file=20):
    """Cartella condivisa dalla webmail Zextras Carbonio dell'ente (…/files/public/link/access/<id>):
    elenca i file con la stessa API pubblica che usa la pagina e li scarica, preferendo computo, elenco prezzi, capitolato."""
    host = re.match(r"https?://[^/]+", u).group(0)
    link = u.rstrip("/").split("/")[-1]
    gql = host + "/services/files/public/graphql/"

    def q(query, var):
        req = urllib.request.Request(gql, data=json.dumps({"query": query, "variables": var}).encode(),
                                     headers={"user-agent": UA, "content-type": "application/json"})
        return json.load(urllib.request.urlopen(req, timeout=60))["data"]
    radice = q("query($l:String!){getPublicNode(node_link_id:$l){id name type}}", {"l": link})["getPublicNode"]
    nodi, coda = [], [(radice["id"], radice["name"])]
    if radice.get("type") != "FOLDER":
        nodi, coda = [(radice["id"], radice["name"], radice["name"])], []
    while coda and len(nodi) < 400:
        fid, percorso = coda.pop(0)
        tok = None
        while True:
            r = q("query($f:ID!,$l:String,$t:String){findNodes(folder_id:$f,limit:100,page_token:$t,node_link_id:$l)"
                  "{nodes{id name type __typename ... on File{extension size}} page_token}}",
                  {"f": fid, "l": link, "t": tok})["findNodes"]
            for n in r["nodes"]:
                nome = n["name"] + ("" if not n.get("extension") or n["name"].lower().endswith("." + n["extension"].lower())
                                    else "." + n["extension"])
                if n["__typename"] == "Folder" or n.get("type") == "FOLDER":
                    coda.append((n["id"], f"{percorso}/{n['name']}"))
                elif (n.get("size") or 0) < MAX_ARCH:
                    nodi.append((n["id"], nome, f"{percorso}/{nome}"))
            tok = r.get("page_token")
            if not tok:
                break
    # stessi documenti in PDF e firmati .p7m: tengo il PDF; prima i documenti economici
    pdf = {os.path.splitext(n)[0].lower() for _, n, _ in nodi if n.lower().endswith(".pdf")}
    nodi = [x for x in nodi if not (x[1].lower().endswith(".p7m") and re.sub(r"\.p7m$", "", x[1].lower()) in {p + ".pdf" for p in pdf} | pdf)]
    nodi = [x for x in nodi if _utile(x[1])]
    nodi.sort(key=lambda x: not re.search(r"comput|prezz|capitolat|quadro|stima|relazion", x[1], re.I))
    files, buono = [], None
    for nid, nome, percorso in nodi:     # tutti i file della cartella
        modi = [buono] if buono else [f"{host}/services/files/public/link/download/{link}/{nid}",
                                       f"{host}/services/files/public/download/{nid}?node_link_id={link}",
                                       f"{host}/services/files/public/link/download/{nid}?node_link_id={link}",
                                       f"{host}/services/files/public/download/{link}/{nid}"]
        for m in modi:
            url = m.replace("{nid}", nid) if buono else m
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": UA}), timeout=120) as r:
                    data = r.read(MAX_ARCH)
                if data[:4] == b"%PDF" or data[:2] == b"PK" or data[:1] == b"0" or data[:4] == b"Rar!":
                    files.append((percorso, data))
                    if not buono:
                        buono = m.replace(nid, "{nid}")
                        print(f"[cloud] carbonio: scarico da {buono[:120]}", file=sys.stderr)
                    break
            except Exception as e:
                if not buono:
                    print(f"[cloud] carbonio {url[:110]} -> {e!r}"[:200], file=sys.stderr)
        if not buono:
            break
    print(f"[cloud] carbonio: {len(nodi)} file utili, {len(files)} scaricati", file=sys.stderr)
    return files


def scarica_esterno(u):
    """Scarica un progetto da un link di condivisione pubblico (stesso limite degli archivi)."""
    # ci si presenta solo come GaraPronta: a chi sembra un browser Dropbox manda la pagina web, non il file (25/12/2026)
    ua = "GaraPronta/1.0 (+https://garapronta.github.io/garapronta/)"
    req = urllib.request.Request(u, headers={"user-agent": ua})
    with urllib.request.urlopen(req, timeout=180) as r:
        buf = corpo(r, lambda da: urllib.request.urlopen(urllib.request.Request(u, headers={"user-agent": ua, "Range": f"bytes={da}-"}), timeout=60), MAX_ARCH)
        cd = r.headers.get("content-disposition") or ""
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', cd)
        nome = unquote(m.group(1)) if m else "progetto_esterno" + (".zip" if buf[:2] == b"PK" else "")
        return nome, buf


def senza_doppi(files):
    visti, out = set(), []
    for nome, data in files:
        k = (os.path.basename(nome).lower(), len(data))
        if k not in visti:
            visti.add(k)
            out.append((nome, data))
    return out


def una(url, cart, cig="", titolo=""):
    """Processo figlio: una sola pagina di gara, con tempo limitato dal processo padre."""
    global _proxy_url
    _TITOLO[0] = titolo
    try:
        esito, metodo, files = gara(cig, url, titolo)
    except Exception as e:
        esito, metodo, files = f"errore {type(e).__name__}", "diretto", []
    scaricati_pagina = len(files)          # prima di togliere i doppioni: lo stesso file elencato due volte conta come scaricato
    files = senza_doppi(files)
    # progetto su cloud esterno (link dentro un PDF di gara)
    # le pagine generiche dell'ente le seguo solo se il computo non c'è già (costano tempo)
    cloud_pagina = list(dict.fromkeys(PAGINA_CLOUD + [u for u in lettori.ELENCATI if CONDIVISI.match(u or "")]))
    # anche i documenti già salvati nei giri precedenti: se oggi il portale non risponde, i loro link si seguono lo stesso
    gia = []
    try:
        if not files and os.path.exists(f"{cart}/testi.json.gz"):
            gia = [(f"{os.path.basename(d.get('nome') or 'doc')}.txt", (d.get("testo") or "").encode())
                   for d in json.load(gzip.open(f"{cart}/testi.json.gz", "rt")) if d.get("testo")]
            print(f"[cloud] portale senza file oggi: cerco i link in {len(gia)} documenti già salvati", file=sys.stderr)
    except Exception:
        gia = []
    esterni = [d for d in map(cloud_diretto, cloud_pagina) if d] + \
        link_esterni(files + gia, True)     # REGOLA: i link alla documentazione si seguono sempre
    esterni, presi, presi_url = list(dict.fromkeys(esterni)), 0, set()
    elenco_gara = list(lettori.ELENCATI)      # i collegamenti delle pagine esterne (es. i 112 di Dropbox) non sono documenti della gara
    if cloud_pagina:
        print(f"[cloud] link cloud nella pagina della gara: {cloud_pagina[:3]}", file=sys.stderr)
    for u in esterni:
        if FILEBROWSER.match(u):                         # cartella File Browser dell'ente
            fb = filebrowser(u)
            if fb:
                files += fb
                metodo += "+cloud"
                presi += 1; presi_url.add(u)
                continue
        if "/files/public/link/access/" in u:          # webmail Carbonio dell'ente
            try:
                fc = carbonio(u)
                if fc:
                    files += fc
                    metodo += "+cloud"
                    presi += 1; presi_url.add(u)
                    continue
            except Exception as e:
                print(f"[cloud] carbonio errore {e!r}"[:200], file=sys.stderr)
        try:
            nome_e, buf = scarica_esterno(u)
            if buf[:4] in (b"%PDF", b"Rar!") or buf[:2] == b"PK" or buf[:6] == b"7z\xbc\xaf\x27\x1c":
                files.append((nome_e, buf))
                metodo += "+cloud"
                presi += 1; presi_url.add(u)
                continue
            fp = pagina_con_file(u, buf.decode("utf-8", "ignore")) if b"<" in buf[:2000] else []
            if fp:
                files += fp
                metodo += "+pagina"
                presi += 1; presi_url.add(u)
                print(f"[cloud] {u[:90]} -> pagina con {len(fp)} file", file=sys.stderr)
                continue
            if len(buf) < 60_000 and ROBOT.search(buf.decode("utf-8", "ignore")):
                VERIFICA_MANUALE.append(u)
                print(f"[cloud] {u[:90]} -> chiede una verifica manuale: non la aggiro", file=sys.stderr)
                continue
            print(f"[cloud] {u[:90]} -> pagina web ({len(buf)} byte), provo col browser", file=sys.stderr)
        except Exception as e:
            try:
                if ROBOT.search(e.read(60_000).decode("utf-8", "ignore")):         # la pagina di verifica arriva con un codice di errore
                    VERIFICA_MANUALE.append(u)
                    continue
            except Exception:
                pass
            print(f"[cloud] {u[:90]} -> {type(e).__name__}, provo col browser", file=sys.stderr)
        try:            # pagine di condivisione che scaricano solo da un pulsante (webmail dell'ente, Carbonio, OneDrive)
            _, fb = browser_scarica(u)
            fb = [(n, d) for n, d in fb if d[:4] in (b"%PDF", b"Rar!") or d[:2] == b"PK" or d[:6] == b"7z\xbc\xaf\x27\x1c"]
            if fb:
                files += fb
                metodo += "+cloud"
                presi += 1; presi_url.add(u)
            print(f"[cloud] browser: {len(fb)} file", file=sys.stderr)
        except Exception as e:
            print(f"[cloud] browser errore {e!r}"[:200], file=sys.stderr)
    # un documento che serve solo a dare un link ("link PFTE.pdf"): se quella pagina non si è aperta, per qualunque motivo, la scheda lo dice
    for nome, data in files:
        try:
            corto = len(re.sub(r"\s+", " ", testo_da(nome, data)[1] or "")) < 1500 if len(data) < 400_000 else False
        except Exception:
            corto = False
        if corto:
            VERIFICA_MANUALE.extend(u for u in link_esterni([(nome, data)]) if u not in presi_url and u not in VERIFICA_MANUALE)
    lettori.ELENCATI[:] = elenco_gara
    try:
        scad_p = scadenza_portale(url) if url.startswith("http") else None
    except Exception:
        scad_p = None
    # REGOLA: le rettifiche e le comunicazioni pubblicate sulla PAGINA della gara (non come file) sono documenti di gara:
    # sopralluogo diventato obbligatorio, scadenze spostate, chiarimenti. Il testo della pagina si salva e si legge.
    pag = re.sub(r"(?i)data e ora (ufficiale|corrente|attuale)\s*:?\s*\d{1,2}/\d{1,2}/\d{4}\s*\d{1,2}:\d{2}(:\d{2})?", "", PAGINA_TESTO[0] or "")
    if len(pag) > 500 and re.search(r"rettific|comunicazion|chiariment|avvis|scadenz|proroga|sopralluog", pag, re.I) \
            and (files or os.path.exists(f"{cart}/testi.json.gz")):
        from datetime import date as _d
        files.append(("PAGINA DELLA GARA SUL PORTALE.txt",
                      f"Pagina della gara sul portale {url} (letta il {_d.today():%d/%m/%Y})\n\n{pag}".encode("utf-8")))
    nf = 0
    if files:
        docs = salva_gara(files, cart)
        nf = len(files)
        if not any(x["caratteri"] > 500 for x in docs):
            esito = "file senza testo (scansioni?)"
        elif [u for u in esterni if u not in VERIFICA_MANUALE] and not presi and not os.environ.get("SERVER_IT"):
            esito = "progetto su cloud da scaricare dall'Italia"   # lo riprova il server italiano (se anche lì non scende, i documenti di gara restano buoni)
    # CONTROLLO CERTOSINO: i documenti elencati sulla pagina della gara devono essere stati scaricati tutti.
    # Se ne manca anche uno, la gara non è "completa": la mail non deve dare per certo quello che c'è nei documenti.
    elencati = len(lettori.ELENCATI)
    scaricati_pagina += sum(1 for c in cloud_pagina if cloud_diretto(c) in presi_url)   # cartelle cloud della pagina
    mancanti = max(0, elencati - scaricati_pagina)
    # cartelle cloud della pagina rimaste chiuse: se l'ente scrive che servono una password, si dice (la password la usa l'impresa)
    for c in cloud_pagina:
        if cloud_diretto(c) not in presi_url and c not in presi_url:
            prot = re.search(r"password|parola\s+chiave", PAGINA_TESTO[0] or "", re.I)
            NON_SCESI.append(f"{c[:160]}: " + ("cartella protetta da password" if prot else "cartella cloud non aperta"))
    # REGOLA (24/12/2026): il progetto indicato con un link dentro un documento e non sceso va detto, mai passare la gara per completa
    if nf and not any(x["tipo"] in ("computo", "elenco_prezzi") for x in docs):
        persi = [u for u in esterni if u not in presi_url and re.search(r"google|dropbox|sharepoint|/s/[A-Za-z0-9]{8,}|/files/public/link/", u)]
        NON_SCESI.extend(f"progetto indicato con un link nei documenti di gara ({u[:110]}): non scaricato" for u in persi[:5])
        mancanti += len(persi)
    print(json.dumps({"scadenza_portale": scad_p, "stato_portale": STATO_PORTALE[0], "esito": esito, "metodo": metodo, "file": nf, "elencati": elencati,
                      "scaricati": scaricati_pagina, "mancanti": mancanti, "non_scesi": NON_SCESI, "verifica_manuale": VERIFICA_MANUALE, "non_letti": NON_LETTI[:300], "traccia": TRACCIA[:40]}))


ACTOR = "nIBsoLkrJU9zeelw0"   # garapronta-fetcher su Apify


def actor_id(tok, nome):
    j = json.load(urllib.request.urlopen(f"https://api.apify.com/v2/acts?token={tok}&my=true&limit=50", timeout=60))
    return next((a["id"] for a in j["data"]["items"] if a["name"] == nome), None)


def apify_scarica(tok, pagine, info=None, actor=ACTOR):
    """Lancia l'actor su Apify, aspetta (max 15 min) e scarica i file trovati. {pagina: [(nome, bytes)]}"""
    A = "https://api.apify.com/v2"
    req = urllib.request.Request(f"{A}/acts/{actor}/runs?token={tok}&memory=2048&timeout=1500",
                                 data=json.dumps({"pages": pagine, "info": info or {}}).encode(),
                                 headers={"content-type": "application/json"}, method="POST")
    run = json.load(urllib.request.urlopen(req, timeout=60))["data"]
    fine = time.time() + 1560
    while run["status"] in ("READY", "RUNNING") and time.time() < fine:
        time.sleep(15)
        run = json.load(urllib.request.urlopen(f"{A}/actor-runs/{run['id']}?token={tok}", timeout=60))["data"]
    print(f"  run Apify {run['id']} {run['status']} {run.get('statusMessage') or ''} · costo {run.get('usageTotalUsd', 0):.3f} $", flush=True)
    items = json.load(urllib.request.urlopen(f"{A}/datasets/{run['defaultDatasetId']}/items?token={tok}&clean=1", timeout=60))
    out = {}
    for it in items:
        files = []
        for f in it.get("files") or []:
            try:
                data = urllib.request.urlopen(
                    f"{A}/key-value-stores/{run['defaultKeyValueStoreId']}/records/{f['key']}?token={tok}", timeout=120).read()
                files.append((f["nome"], data))
            except Exception:
                pass
        out[it["page"]] = files
        if not files:
            print(f"  {'apify':7} {it.get('esito', '?'):14} {urlparse(it['page']).netloc}", flush=True)
    return out


def lista(tsv, outdir):
    """Sul server: legge 'url\tcig\ttitolo' e stampa 'url\tjson' per ogni gara (3 alla volta)."""
    from concurrent.futures import ThreadPoolExecutor
    righe = [l.rstrip("\n").split("\t") + ["", ""] for l in open(tsv, encoding="utf-8") if l.strip()]

    def uno(r):
        url, cig, tit = r[0], r[1], r[2]
        try:
            p = subprocess.run([sys.executable, __file__, "--una", url, f"{outdir}/{cig}", cig, tit],
                               capture_output=True, text=True, timeout=1500)
            ris = json.loads((p.stdout.strip().splitlines() or ["{}"])[-1] or "{}")
        except Exception:
            ris = {}
        print(url + "\t" + json.dumps(ris or {"esito": "troppo lenta", "metodo": "-", "file": 0}), flush=True)
    with ThreadPoolExecutor(max_workers=3) as ex:
        list(ex.map(uno, righe))


TRACCE_SERVER = {}     # passi del browser sul server italiano per le gare rimaste senza file


def vps_giro(falliti, unici, titoli, base):
    """Manda le gare fallite al server italiano, le fa leggere lì e riporta indietro i testi."""
    host, d = os.environ["VPS_HOST"], os.path.dirname(os.path.abspath(__file__))
    # cartelle separate per giorno E per giro: la passata completa e una gara rifatta a mano possono girare insieme
    tag = re.sub(r"\W", "", base)[-8:] + f"_{os.environ.get('GITHUB_RUN_ID', '')}_{os.getpid()}_{int(time.time())}"      # unica anche quando più parti dello stesso giro lavorano insieme
    ssh = ["sshpass", "-e", "ssh", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=20", f"root@{host}"]
    scp = ["sshpass", "-e", "scp", "-o", "StrictHostKeyChecking=no"]
    with open(f"/tmp/vps_{tag}.tsv", "w", encoding="utf-8") as f:
        for u in falliti:
            t = titoli.get(unici[u], "").replace("\t", " ").replace("\n", " ")
            f.write(f"{u}\t{unici[u]}\t{t}\n")
    subprocess.run(scp + [f"{d}/lettori.py", f"{d}/documenti.py", f"/tmp/vps_{tag}.tsv", f"root@{host}:/opt/garapronta/"],
                   check=True, timeout=120)
    r = subprocess.run(ssh + [f"cd /opt/garapronta && rm -rf /tmp/gp_{tag} && mkdir -p /tmp/gp_{tag} && "
                              f"SERVER_IT=1 ./venv/bin/python documenti.py --lista vps_{tag}.tsv /tmp/gp_{tag}"],
                       capture_output=True, text=True, timeout=3600)
    for riga in (r.stderr or "").splitlines():          # avvisi del server italiano (cloud, archivi, file non letti)
        if re.search(r"\[(cloud|filebrowser|rar|digitalpa|salva)\]", riga):
            print("  VPS " + riga[:220], file=sys.stderr)
    out = {}
    for l in r.stdout.splitlines():
        if "\t" in l:
            u, j = l.split("\t", 1)
            try:
                out[u] = json.loads(j)
            except Exception:
                pass
    for u, x in out.items():
        if not x.get("file"):
            print(f"  VPS {urlparse(u).netloc}: {x.get('esito')} ({x.get('metodo')})", file=sys.stderr)
    if not out or not any(x.get("file") for x in out.values()):
        print("  VPS nessun risultato; ultime righe: " + " | ".join((r.stderr or "").strip().splitlines()[-6:])[:600], file=sys.stderr)
    for u, x in out.items():
        if not x.get("file") and x.get("traccia"):
            TRACCE_SERVER[u] = x["traccia"]
    ok = {u: x for u, x in out.items() if x.get("file", 0) > 0}
    if ok:
        os.makedirs(base, exist_ok=True)
        tar = subprocess.run(ssh + [f"tar czf - -C /tmp/gp_{tag} ."], capture_output=True, timeout=600).stdout
        subprocess.run(["tar", "xzf", "-", "-C", base], input=tar, check=True)
    subprocess.run(ssh + [f"rm -rf /tmp/gp_{tag} /opt/garapronta/vps_{tag}.tsv"], capture_output=True, timeout=120)      # la cartella temporanea di questo giro
    return ok




def link_ted(url_ted):
    """Dall'avviso europeo (TED, eForms) prende l'indirizzo dei documenti di gara (BT-15)."""
    m = re.search(r"NOTICE:([0-9]+-[0-9]{4})", url_ted or "")
    if not m:
        return []
    for _ in range(4):        # TED a volte risponde 202 (sta preparando il file): si aspetta e si riprova
        st, hd, body, _ = _get(f"https://ted.europa.eu/it/notice/{m.group(1)}/xml", headers={"accept": "application/xml"})
        if st == 200 and body:
            break
        time.sleep(6)
    if st != 200 or not body:
        return []
    x = body.decode("utf-8", "ignore")
    out = []
    for blocco in re.findall(r"<cac:CallForTendersDocumentReference>(.*?)</cac:CallForTendersDocumentReference>", x, re.S):
        out += re.findall(r"<cbc:URI>([^<]+)</cbc:URI>", blocco)
    out += re.findall(r"<cbc:AccessToolsURI>([^<]+)</cbc:AccessToolsURI>", x)
    visti = []
    for u in out:
        u = unescape(u.strip())
        if u.startswith("http") and u not in visti:
            visti.append(u)
    return visti[:3]

def _nostra(a, it):
    """Lavori, più impianti-manutenzioni e servizi tecnici (pipeline/settori.py)."""
    if (it.get("natura") or "").lower() == "lavori":
        return True
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import settori
    return bool(settori.di(a, it))


def giorno_default():
    """Di sera (dalle 18 ora italiana) il giorno stesso, per il giro serale; altrimenti ieri."""
    from zoneinfo import ZoneInfo
    ora = datetime.now(ZoneInfo("Europe/Rome"))
    return (ora if ora.hour >= 18 else ora - timedelta(days=1)).strftime("%d/%m/%Y")


def main():
    giorno = os.environ.get("DATA") or giorno_default()
    d = datetime.strptime(giorno, "%d/%m/%Y")
    avvisi = json.load(gzip.open(f"data/{d:%Y/%m/%d}.json.gz", "rt"))
    solo = {x.strip() for x in (os.environ.get("SOLO_CIG") or "").split(",") if x.strip()}
    righe, titoli, ted, cf_di, ente_di = [], {}, {}, {}, {}
    for a in avvisi:
        if a["tipo"] != "avviso" or a["tipologia"] not in ("BANDI", "INDAGINI_DI_MERCATO_SOTTO_SOGLIA", "INDAGINI_DI_MERCATO_PARI_O_SOPRA_SOGLIA"):
            continue
        # si apre la pagina una volta sola per avviso; se è chiesto un lotto preciso (es. il 4) si usa quello, non il primo
        for it in sorted(a["items"], key=lambda i: 0 if i.get("cig") in solo else 1):
            if _nostra(a, it) and a.get("link") and it.get("cig"):
                righe.append((it["cig"], a["link"], a["tipologia"]))
                if a.get("ted"):
                    ted[it["cig"]] = a["ted"]
                ente_di[it["cig"]] = a.get("ente") or ""
                if a.get("cf_ente"):
                    cf_di[it["cig"]] = a["cf_ente"]
                t = a.get("titolo") or ""
                titoli[it["cig"]] = (t if len(lettori.parole_chiave(t)) >= 5 else f'{t} {it.get("descr") or ""}'.strip())[:500]
                break
    if solo:
        righe = [r for r in righe if r[0] in solo]
    base = f"testi/{d:%Y/%m/%d}"
    gia_ok = set()
    if not solo and os.path.exists(f"{base}/rapporto.json"):   # giro del mattino dopo quello serale: solo le gare nuove o fallite
        gia_ok = {r["cig"] for r in json.load(open(f"{base}/rapporto.json"))
                  if r.get("esito") == "ok" and not r.get("mancanti")}     # se mancava qualche documento, si riprova
        righe = [r for r in righe if r[0] not in gia_ok]
        print(f"   {len(gia_ok)} gare già lette nel giro precedente", flush=True)
    if os.environ.get("SOLO_URL"):      # prove mirate: solo le gare il cui link corrisponde (es. traspare|acquistinretepa)
        righe = [r for r in righe if re.search(os.environ["SOLO_URL"], r[1])]
    righe = righe[: int(os.environ.get("MAX_GARE", "200"))]
    print(f"== {giorno}: {len(righe)} gare da leggere · proxy {'sì' if os.environ.get('APIFY_TOKEN') else 'no'}", flush=True)
    base = f"testi/{d:%Y/%m/%d}"
    unici = {}
    for cig, url, _ in righe:
        unici.setdefault(url, cig)
    from concurrent.futures import ThreadPoolExecutor
    fatte = [0]
    import threading
    uno_alla_volta = threading.Lock()

    def lancia(item):      # Traspare: una gara alla volta e con una pausa, per non pesare sul loro sito
        if "traspare.com" not in item[0]:
            return lancia_una(item)
        with uno_alla_volta:
            ris = lancia_una(item)
            time.sleep(10)
            return ris

    def lancia_una(item):
        url, cig = item
        t = time.time()
        try:
            r = subprocess.run([sys.executable, __file__, "--una", url, f"{base}/{cig}", cig, titoli.get(cig, "")],
                               capture_output=True, text=True, timeout=6600)
            ris = json.loads((r.stdout.strip().splitlines() or ["{}"])[-1] or "{}") or {"esito": "errore", "metodo": "-", "file": 0}
            for riga in (r.stderr or "").splitlines():          # avvisi utili (RAR non aperti, progetto su cloud)
                if riga.startswith(("[rar]", "[cloud]", "[digitalpa]")):
                    print(f"        {cig} {riga[:200]}", flush=True)
        except subprocess.TimeoutExpired:
            ris = {"esito": "troppo lenta", "metodo": "-", "file": 0}
        except Exception as e:
            ris = {"esito": f"errore {type(e).__name__}", "metodo": "-", "file": 0}
        fatte[0] += 1
        print(f"  [{fatte[0]:3}] {time.time() - t:4.0f}s {ris['esito']:24} {ris['file']:2} file  {urlparse(url).netloc}", flush=True)
        return url, ris
    with ThreadPoolExecutor(max_workers=8) as ex:
        risultati = dict(ex.map(lancia, unici.items()))
    # 25/12/2026: "sito non raggiungibile ora" e gli errori di rete mancavano: il server italiano non li riprovava mai (60 gare perse a dicembre)
    DA_RIFARE = ("sito non raggiungibile ora", "sito con certificato non valido", "bloccata", "link senza file", "nessun file trovato", "troppo lenta", "errore", "file senza testo",
                 "progetto su cloud da scaricare dall'Italia", "documenti riservati agli invitati")   # riservata: la pagina può aprirsi dopo
    # --- secondo giro: server italiano (Aruba) con Chrome, gratis
    falliti = [u for u, r in risultati.items() if r["esito"].startswith(DA_RIFARE)]
    if falliti and os.environ.get("VPS_HOST") and os.environ.get("SSHPASS"):
        print(f"\n== Server italiano: riprovo {len(falliti)} pagine", flush=True)
        try:
            for url, ris in vps_giro(falliti, unici, titoli, base).items():
                risultati[url] = {**ris, "metodo": "server-IT/" + ris.get("metodo", "")}
                print(f"  server  {ris['esito']:24} {ris['file']:2} file  {urlparse(url).netloc}", flush=True)
        except Exception as e:
            print(f"  Server italiano non disponibile: {e}", flush=True)
        for u, tr in TRACCE_SERVER.items():
            if u in risultati and not risultati[u].get("file"):
                risultati[u]["traccia_server"] = tr[:40]
    # --- terzo giro: le pagine ancora fallite passano dal programma su Apify (proxy residenziale)
    tok = os.environ.get("APIFY_TOKEN")
    falliti = [u for u, r in risultati.items() if r["esito"].startswith(DA_RIFARE)]
    SOLO = ("traspare",)   # piattaforme dove il proxy Apify ha dato risultati
    falliti = [u for u in falliti if any(k in u for k in SOLO)]
    if tok and falliti:
        print(f"\n== Apify (proxy italiano): riprovo {len(falliti)} pagine", flush=True)
        try:
            for url, files in apify_scarica(tok, falliti, {u: [unici[u], titoli.get(unici[u], "")] for u in falliti}).items():
                if not files:
                    continue
                cig = unici[url]
                docs = salva_gara(files, f"{base}/{cig}")
                es = "ok" if any(x["caratteri"] > 500 for x in docs) else "file senza testo (scansioni?)"
                risultati[url] = {"esito": es, "metodo": "apify-IT", "file": len(files)}
                print(f"  apify ok {len(files):2} file  {urlparse(url).netloc}", flush=True)
        except Exception as e:
            print(f"  Apify non disponibile: {e}", flush=True)
        # --- terzo giro: Chrome vero su Apify con indirizzo italiano (START, MEPA, piattaforme difficili)
        ancora = [u for u in falliti if risultati[u]["esito"] != "ok"]
        if ancora and os.environ.get("APIFY_BROWSER") == "1":
            print(f"\n== Apify browser (Chrome + proxy italiano): riprovo {len(ancora)} pagine", flush=True)
            try:
                bid = actor_id(tok, "garapronta-browser")
                for url, files in apify_scarica(tok, ancora, None, bid).items():
                    if not files:
                        continue
                    cig = unici[url]
                    docs = salva_gara(files, f"{base}/{cig}")
                    es = "ok" if any(x["caratteri"] > 500 for x in docs) else "file senza testo (scansioni?)"
                    risultati[url] = {"esito": es, "metodo": "apify-browser", "file": len(files)}
                    print(f"  browser ok {len(files):2} file  {urlparse(url).netloc}", flush=True)
            except Exception as e:
                print(f"  Apify browser non disponibile: {e}", flush=True)
    # --- giro TED: per le gare europee l'avviso TED indica l'indirizzo dei documenti, spesso diverso da quello dato all'ANAC
    falliti = [u for u, r in risultati.items() if r["esito"].startswith(DA_RIFARE) and unici[u] in ted]
    if falliti:
        alt = {}
        for u in falliti:
            try:
                for v in link_ted(ted[unici[u]]):
                    if v.rstrip("/") != u.strip().rstrip("/"):
                        alt[v] = u
                        break
            except Exception:
                continue
        if alt:
            print(f"\n== TED: {len(alt)} gare con un indirizzo dei documenti diverso", flush=True)
            with ThreadPoolExecutor(max_workers=6) as ex:
                for v, ris in ex.map(lambda v: (v, lancia((v, unici[alt[v]]))[1]), list(alt)):
                    if ris["esito"] == "ok":
                        risultati[alt[v]] = {**ris, "metodo": "ted/" + ris.get("metodo", "")}
            ancora = [v for v in alt if risultati[alt[v]]["esito"] != "ok"]
            if ancora and os.environ.get("VPS_HOST") and os.environ.get("SSHPASS"):
                try:
                    for v, ris in vps_giro(ancora, {v: unici[alt[v]] for v in ancora}, titoli, base).items():
                        risultati[alt[v]] = {**ris, "metodo": "ted/server-IT/" + ris.get("metodo", "")}
                except Exception as e:
                    print(f"  Server italiano non disponibile (TED): {e}", flush=True)
            print(f"  TED: {sum(1 for v in alt if risultati[alt[v]]['esito'] == 'ok')} recuperate", flush=True)
    # --- giro "sito dell'ente": Traspare e MEPA bloccano i programmi; spesso l'ente pubblica bando e disciplinare
    # anche sul proprio sito (Amministrazione trasparente, Bandi di gara, Albo pretorio). Il sito viene dall'Indice PA.
    try:
        siti = json.load(gzip.open("indici/ipa_siti.json.gz", "rt"))
    except Exception:
        siti = {}
    try:
        alt_cf = {c: v.get("cf", "") for c, v in json.load(open("diag/alternative.json")).items()}
    except Exception:
        alt_cf = {}
    nomi_enti = {}
    try:
        E = json.load(gzip.open("indici/enti.json.gz", "rt"))
        import garapronta as _g
        nomi_enti = {c: (E.get(_g._norm(n)) or {}).get("cf", "") for c, n in ente_di.items()}
    except Exception as ex:
        print("  nomi degli enti non disponibili:", repr(ex)[:120], flush=True)
    # piattaforme che non si possono leggere (rispettiamo il rifiuto) o link generici: la strada giusta è il sito dell'ente, che per legge pubblica gli stessi atti
    bloccate = [u for u, r in risultati.items() if r["esito"] != "ok" and not r["esito"].startswith("documenti riservati")
                and re.search(r"traspare\.com|acquistinretepa|acquistitelematici|maggiolicloud|PortaleAppalti|sintel|ariaspa|anticorruzione|albofornitori|jaggaer|halley", u, re.I)]
    da_sito = {}
    for u in bloccate:
        cf = cf_di.get(unici[u]) or alt_cf.get(unici[u], "") or nomi_enti.get(unici[u], "")
        if siti.get(cf):
            da_sito[siti[cf].rstrip("/") + "/#" + unici[u]] = u
    if da_sito:
        print(f"\n== Sito dell'ente: {len(da_sito)} gare da cercare sul sito istituzionale", flush=True)
        ancora = list(da_sito)
        if os.environ.get("VPS_HOST") and os.environ.get("SSHPASS"):
            try:
                for v, ris in vps_giro(ancora, {v: unici[da_sito[v]] for v in ancora}, titoli, base).items():
                    cig = unici[da_sito[v]]
                    try:      # sul sito dell'ente si trova di tutto: tengo solo se i documenti citano il CIG della gara
                        testi = json.load(gzip.open(f"{base}/{cig}/testi.json.gz", "rt"))
                        giusti = any(cig in (x.get("testo") or "") for x in testi)
                    except Exception:
                        giusti = False
                    if giusti:
                        risultati[da_sito[v]] = {**ris, "metodo": "sito-ente/server-IT/" + ris.get("metodo", "")}
                    else:
                        shutil.rmtree(f"{base}/{cig}", ignore_errors=True)
            except Exception as e:
                print(f"  Server italiano non disponibile (sito ente): {e}", flush=True)
        print(f"  sito dell'ente: {sum(1 for v in da_sito if risultati[da_sito[v]]['esito'] == 'ok')} recuperate", flush=True)
    # documenti di gara scaricati, manca solo il progetto messo su un cloud: la gara è letta ma INCOMPLETA (non "fallita"), e la scheda dice cosa manca
    for u, x in risultati.items():
        if x["esito"].startswith("progetto su cloud") and x.get("file"):
            x["esito"], x["mancanti"] = "ok", max(1, x.get("mancanti") or 0)
            if not x.get("non_scesi"):
                x["non_scesi"] = ["progetto indicato con un link nei documenti di gara: non scaricato"]
    esiti, per_piatt, rapporto = Counter(), {}, []
    for cig, url, tip in righe:
        r = risultati[url]
        p = piattaforma(url)
        e = r["esito"].split(" (")[0]
        esiti[e] += 1
        per_piatt.setdefault(p, Counter())[e] += 1
        rapporto.append({"cig": cig, "url": url, "piattaforma": p, **r})
    os.makedirs(base, exist_ok=True)
    if (solo or gia_ok) and os.path.exists(f"{base}/rapporto.json"):   # tengo le gare già lette, aggiorno le altre
        nuovi = {r["cig"] for r in rapporto}
        vecchio = [r for r in json.load(open(f"{base}/rapporto.json")) if r["cig"] not in nuovi]   # tutte le altre restano com'erano
        rapporto = vecchio + rapporto
    # gare a lotti: i documenti sono gli stessi per tutti i lotti dello stesso avviso -> li copio a ogni lotto
    fatti = {r["cig"]: r for r in rapporto}
    for a in avvisi:
        if a.get("tipo") != "avviso" or a.get("tipologia") not in ("BANDI", "INDAGINI_DI_MERCATO_SOTTO_SOGLIA", "INDAGINI_DI_MERCATO_PARI_O_SOPRA_SOGLIA"):
            continue
        lotti = [it["cig"] for it in a.get("items") or [] if it.get("cig") and _nostra(a, it)]
        primo = next((c for c in lotti if c in fatti), None)
        if not primo:
            continue
        for c in lotti:
            if c == primo or (c in fatti and fatti[c].get("esito") == "ok"
                              and (fatti[c].get("file") or 0) >= (fatti[primo].get("file") or 0)):
                continue        # i lotti restano com'erano solo se hanno già almeno i documenti del primo lotto
            if fatti[primo].get("esito") == "ok" and os.path.isdir(f"{base}/{primo}"):
                os.makedirs(f"{base}/{c}", exist_ok=True)
                for f in os.listdir(f"{base}/{primo}"):
                    if f.endswith(".json.gz"):
                        shutil.copyfile(f"{base}/{primo}/{f}", f"{base}/{c}/{f}")
            r = {**fatti[primo], "cig": c, "lotto_di": primo}
            rapporto = [x for x in rapporto if x["cig"] != c] + [r]
    os.makedirs(base, exist_ok=True)
    json.dump(rapporto, open(f"{base}/rapporto.json", "w"), ensure_ascii=False, indent=1)
    if not solo:
        from zoneinfo import ZoneInfo
        giro = "mattina" if datetime.now(ZoneInfo("Europe/Rome")).hour < 18 else "sera"
        open(f"{base}/giro_{giro}", "w").write(datetime.now(timezone.utc).isoformat())
    ok = esiti.get("ok", 0)
    print(f"\nCOPERTURA: {ok}/{len(righe)} gare con documenti ({ok / max(1, len(righe)) * 100:.0f}%)")
    print("Esiti:", dict(esiti))
    for p, c in sorted(per_piatt.items(), key=lambda x: -sum(x[1].values()))[:20]:
        print(f"  {p:45} {dict(c)}")


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "--una":
        try:      # se la memoria finisce si ferma solo questa gara, non tutta la macchina con le altre
            open("/proc/self/oom_score_adj", "w").write("1000")
        except OSError:
            pass
        una(sys.argv[2], sys.argv[3], *(sys.argv[4:6]))
    elif len(sys.argv) == 4 and sys.argv[1] == "--lista":
        lista(sys.argv[2], sys.argv[3])
    else:
        main()
