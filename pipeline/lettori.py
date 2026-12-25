"""GaraPronta — lettori delle piattaforme di gara (condivisi tra GitHub e l'actor Apify).

Uso: trova(url, cig, titolo, get) -> lista di elementi:
      ("url", link_al_file)            da scaricare con la stessa sessione
      ("file", nome, bytes)            già scaricato (es. START)
`get(url, method="GET", data=None, headers=None)` -> (status, headers_minuscoli, bytes, url_finale)
"""
import base64, json, re, time
import unicodedata
from html import unescape
from urllib.parse import urljoin, urlparse, parse_qs, unquote

JS_START = """async (tid) => {
  const j = async u => { const r = await fetch(u); return r.ok ? r.json() : null };
  let tipo = 'open_procedure';
  try { const t = await (await fetch('/tendering-api/tenders/tenderType/' + tid)).text(); if (t && t.length < 60) tipo = t.replace(/"/g,''); } catch(e) {}
  const info = await j(`/tendering-api/tenders/${tipo}/${tid}/basic-info`);
  if (!info) return [];
  const pr = s => { s = s.toLowerCase(); const k = ['disciplinar','invito','bando','avviso','criteri','capitolat']; for (let i=0;i<k.length;i++) if (s.includes(k[i])) return i; return 10; };
  const atts = (info.attachments||[]).filter(a => a.file && a.whoCanDownload === 'anyone' && !a.isDeleted)
     .sort((a,b) => pr(((a.description||{}).it_IT||'')+a.file.fileName) - pr(((b.description||{}).it_IT||'')+b.file.fileName)).slice(0,10);
  const out = [];
  for (const a of atts) {
    try {
      const t = await j(`/tendering-api/tenders/${tipo}/${tid}/attachments/${a.id}/template`);
      const r = await fetch(t.redirectUrl); const b = new Uint8Array(await r.arrayBuffer());
      let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode.apply(null, b.subarray(i, i + 32768));
      out.push([a.file.fileName, btoa(s)]);
    } catch(e) {}
  }
  return out;
}"""

CLOUD = re.compile(r"^https?://[^\s\"'<>]*(?:/index\.php/s/[A-Za-z0-9]{8,}|/s/[A-Za-z0-9]{12,}$|/files/public/link/|dropbox\.com/|"
                   r"drive\.google\.com/|sharepoint\.com/|1drv\.ms/|we\.tl/|wetransfer\.com/)", re.I)
UA = ""      # lo imposta documenti.py: ci presentiamo sempre come GaraPronta
EST = (".pdf", ".p7m", ".zip", ".doc", ".docx", ".rtf", ".odt")
PATTERN = [
    r"/?allegati/open\.php\?[^\"'\s<>]+",                                   # TuttoGare
    r"[^\"'\s<>]*downloadDocumentoPubblico\.action[^\"'\s<>]*",            # Maggioli PortaleAppalti
    r"[^\"'\s<>]*fs_public_action\?do=download_document[^\"'\s<>]*",       # Traspare
    r"[^\"'\s<>]*/file/download/[^\"'\s<>]+",                              # DigitalPA / acquistitelematici
]


def js_escape(s):
    """Equivalente di escape() di JavaScript (usato da SardegnaCAT/EmPULIA/Intercent-ER e simili)."""
    out = []
    for ch in s:
        if ch.isascii() and (ch.isalnum() or ch in "@*_+-./"):
            out.append(ch)
        elif ord(ch) < 256:
            out.append("%%%02X" % ord(ch))
        else:
            out.append("%%u%04X" % ord(ch))
    return "".join(out)


def _prio(h):
    n = h.lower()
    try:
        q = parse_qs(urlparse(h).query)
        if "filename" in q:
            n += base64.b64decode(q["filename"][0]).decode("utf-8", "ignore").lower()
        if "TECHVALUE" in h:
            n += unquote(h).lower()
    except Exception:
        pass
    for i, k in enumerate(["disciplinar", "invito", "bando", "avviso", "criteri", "capitolat", "elenco", "computo"]):
        if k in n:
            return i
    return 20 if re.search(r"progett|elaborat|tavol|esecutiv|\.zip", n) else 10


def link_file(html, base):
    html = unescape(html)
    trovati = []
    for p in PATTERN:
        trovati += re.findall(p, html)
    # Piattaforme "AF" (SardegnaCAT, EmPULIA, Intercent-ER, aflink): window.open('…TECHVALUE=' + escape('…') + '…')
    for a, b, c in re.findall(r"""['"](https?://[^'"]*?DisplayAttach\.ASP\?[^'"]*?TECHVALUE=)['"]\s*\+\s*escape\(\s*['"]([^'"]+)['"]\s*\)\s*\+\s*['"]([^'"]*)['"]""", html, re.I):
        trovati.append(a + js_escape(b) + c)
    # portali trasparenza JCityGov (…trasparenza-valutazione-merito.it): window.open(atob('…indirizzo in base64…'))
    for b64 in re.findall(r"window\.open\(\s*atob\(\s*['\"]([A-Za-z0-9+/=]{20,})['\"]", html):
        try:
            u = base64.b64decode(b64 + "=" * (-len(b64) % 4)).decode("utf-8", "ignore")
            if u.startswith("http"):
                trovati.append(u)
        except Exception:
            pass
    for href in re.findall(r"href=[\"']([^\"']+)[\"']", html, re.I):
        h = href.lower()
        if CLOUD.search(href):          # cartella o file su cloud dell'ente (Nextcloud, Drive, Dropbox, OneDrive, WeTransfer)
            trovati.append(href)
            continue
        if re.search(r"\.(css|js|svg|png|jpe?g|gif|ico|woff2?|ttf)(\?|$)", unquote(h.split("#")[0])) or "flyimg" in h:   # grafica del sito, non documenti
            continue
        if (h.split("?")[0].endswith(EST) or re.search(r"(download|scarica|getfile|allegato|attachment)[^/]*([?=&]|$)", h)
                or "/downloadproxy/" in h) \
                and not re.search(r"(login|registra|password|javascript:|mailto:|verifica|cookie|privacy)", h):
            trovati.append(href)
    trovati.sort(key=_prio)
    out, visti = [], set()
    for t in trovati:
        u = re.sub(r";jsessionid=[^?]+", "", urljoin(base, t.strip()))
        # Maggioli PortaleAppalti, documenti firmati (.p7m: bando, disciplinare, progetto): il link passa dalla cornice
        # della pagina (ppgare_detail.wp?actionPath=...) che restituisce una pagina, non il file. Uso l'indirizzo diretto.
        m = re.search(r"actionPath=(/ExtStr2)?/do/FrontEnd/DocDig/downloadDocumentoPubblico\.action.*?[?&]id=(\d+)", u)
        if m:
            radice = u.split("/it/ppgare_detail.wp")[0].split("/ppgare_detail.wp")[0]
            # è il link "Scarica il documento di origine" della pagina con le firme (pos=1: il PDF senza la busta della firma)
            u = f"{radice}/do/FrontEnd/FirmaDigitale/downloadDocumentoPubblico.action?id={m.group(2)}&idprg=PG&pos=1&uuid="
        if u not in visti and urlparse(u).scheme in ("http", "https"):
            visti.add(u)
            out.append(u)
    # controllo certosino: quanti documenti elenca la pagina di gara (il massimo visto in questo processo)
    if len(out) > len(ELENCATI):
        ELENCATI[:] = out
    return out[:120]     # tutti i documenti della pagina: il controllo certosino li conta e li scarica tutti


ELENCATI = []     # link ai documenti trovati sulla pagina della gara: servono a verificare di averli scaricati tutti


# ---------------------------------------------------------------- START Toscana (API pubblica)
def start_toscana(url, get):
    m = re.search(r"/tenders/([0-9]{6}-[0-9]{4})", url)
    if not m:
        return []
    tid = m.group(1)
    host = "https://" + urlparse(url).netloc
    st, h, body, _ = get(f"{host}/tendering-api/tenders/tenderType/{tid}", headers={"accept": "application/json"})
    tipo = body.decode("utf-8", "ignore").strip().strip('"') if st == 200 else "open_procedure"
    try:
        tipo = json.loads(body).get("type", tipo) if body[:1] == b"{" else tipo
    except Exception:
        pass
    st, h, body, _ = get(f"{host}/tendering-api/tenders/{tipo}/{tid}/basic-info", headers={"accept": "application/json"})
    if st != 200:
        return []
    info = json.loads(body)
    atts = [a for a in info.get("attachments") or [] if a.get("file") and a.get("whoCanDownload") == "anyone"
            and not a.get("isDeleted")]
    atts.sort(key=lambda a: _prio(((a.get("description") or {}).get("it_IT") or "") + (a["file"].get("fileName") or "")))
    out, t0 = [], time.time()
    for a in atts:          # REGOLA: tutti i documenti, nessun taglio
        if time.time() - t0 > 1500:
            break
        try:     # un allegato che non scende (troppo grande, lento) non deve far perdere gli altri
            st, h, body, _ = get(f"{host}/tendering-api/tenders/{tipo}/{tid}/attachments/{a['id']}/template",
                                 headers={"accept": "application/json"})
            if st != 200:
                continue
            red = json.loads(body).get("redirectUrl")
            if not red:
                continue
            st, h, data, _ = get(urljoin(host, red))
            if st == 200 and data:
                out.append(("file", a["file"].get("fileName") or "documento", data))
        except Exception:
            continue
    return out


# ---------------------------------------------------------------- link generici (home page dell'ente)
VUOTE_T = set("""della delle dello degli dell dalla nella sulla alla agli per con del dei gara procedura aperta negoziata appalto affidamento lavori servizio servizi
europea telematica sensi art artt dlgs lgs decreto legislativo comune lotto lotti accordo quadro criterio offerta economicamente vantaggiosa avviso bando indagine mercato
manifestazione interesse complessivi procedure pubblico pubblica intervento interventi opere realizzazione progetto manutenzione straordinaria ordinaria ristrutturazione""".split())


def parole_chiave(t):
    """Parole che distinguono una gara dalle altre (niente formule comuni a tutte)."""
    t = unicodedata.normalize("NFD", unescape(t or "").lower()).encode("ascii", "ignore").decode()
    return [w for w in dict.fromkeys(re.findall(r"[a-z0-9]{4,}", t)) if w not in VUOTE_T and not re.fullmatch(r"20[12]\d", w)]


def somiglia(titolo, testo):
    """Quota delle parole distintive del titolo presenti nel testo (0 se il titolo è troppo generico per dirlo)."""
    w = parole_chiave(titolo)[:18]
    if len(w) < 3:
        return 0
    x = set(parole_chiave(testo))
    return sum(1 for a in w if a in x) / len(w)


def _testo(h):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", h or "")))).strip()


def pagina_generica(url, html="", titolo=""):
    """Il link dell'ente non porta alla gara ma alla pagina iniziale o a un elenco: i file che si vedono lì possono essere di altre gare."""
    u = urlparse(url)
    if re.search(r"\d{3,}|codice=|[?&]id\w*=|uuid=", u.path + "?" + u.query, re.I):
        return False
    if re.fullmatch(r"/?(?:it|it-it|home|index\.\w+|homepage|portale|sitepages/home\.aspx)?/?", u.path, re.I):
        return True
    if len(parole_chiave(titolo)) < 3:       # titolo troppo generico per giudicare: si prende la pagina com'è
        return False
    capo = " ".join(" ".join(x) for x in re.findall(r"(?is)<title>(.*?)</title>|<h1[^>]*>(.*?)</h1>", html or ""))
    return somiglia(titolo, _testo(capo)) < .5


def blocco_della_gara(html, base, cig, titolo):
    """Pagina con l'elenco di tante gare: solo i documenti del riquadro che nomina il CIG (o il titolo) della nostra."""
    tutti = len(link_file(html, base))
    for tag in (r"<tr\b", r"<article\b", r"<(?:div|section)[^>]+accordion-item", r"<(?:div|section|li)[^>]+class=[\"'][^\"']*\bcard\b", r"<h6\b", r"<h5\b", r"<h4\b", r"<h3\b", r"<h2\b", r"<li\b"):
        pezzi = re.split(f"(?i)(?={tag})", html)
        if len(pezzi) < 3:
            continue
        for x in pezzi[1:]:
            t = _testo(x[:60000])
            if (cig and cig in t) or somiglia(titolo, t[:1500]) >= .7:
                l = link_file(x, base)
                if l and len(l) < max(2, tutti * .7):
                    return l
    return []


SEZIONI = [(9, r"bandi di gara in corso|gare in corso|procedure in corso|bandi (?:e avvisi )?(?:attivi|in corso)|avvisi (?:di gara|e bandi)|gare e appalti|gare d.appalto|manifestazion\w+ (?:di |d.)interesse|indagin\w+ di mercato"),
           (8, r"bandi di gara e contratti|bandi[-_ ]di[-_ ]gara|bandi[-_ ]gara|gare[-_ ]e[-_ ]contratti|bandi e avvisi|avvisi e bandi|atti relativi alle procedure|informazioni sulle singole procedure"),
           (6, r"^\s*(?:bandi|gare|avvisi|appalti)\s*$|/novita/avvisi|/avvisi/?$|/bandi/?$|albo pretorio"),
           (4, r"amministrazione[-_ ]trasparente|societ[àa][-_ ]trasparente|^\s*novit[àa]\s*$|/novita/?$|^\s*notizie\s*$")]


ALTROVE = re.compile(r"anticorruzione\.it|normattiva|gazzettaufficiale|europa\.eu|facebook|instagram|twitter|youtube|google|linkedin|whatsapp|telegram|traspare\.com|acquistitelematici|acquistinretepa", re.I)     # altri siti generali, o piattaforme che non si leggono


def cerca_nel_sito(html, base, cig, titolo, get, max_pagine=28):
    """Dalla pagina iniziale dell'ente alla pagina della nostra gara, come farebbe una persona: sezioni bandi/avvisi, poi il titolo o il CIG.
    Si accetta SOLO una pagina che nomina il CIG o ha il titolo della gara: mai documenti presi a caso."""
    radice = ".".join(urlparse(base).netloc.lower().split(":")[0].split(".")[-2:])
    visti, coda, n, passi = {base.rstrip("/")}, [], 0, []

    def buona(h, u):
        t = _testo(h)
        capo = " ".join(" ".join(x) for x in re.findall(r"(?is)<title>(.*?)</title>|<h[12][^>]*>(.*?)</h[12]>", h))
        return somiglia(titolo, _testo(capo)) >= .6 or (cig and cig in t and len(set(re.findall(r"\b[AB][A-F0-9]{9}\b", t))) <= 12)

    def esamina(h, u, prof):
        for m in re.finditer(r"(?is)<a\b([^>]*)>(.*?)</a>", h):
            hr = re.search(r"(?is)href\s*=\s*[\"']([^\"'#]+)", m[1])
            if not hr or hr[1].lower().startswith(("javascript", "mailto", "tel")):
                continue
            l = urljoin(u, unescape(hr[1]).strip())
            if not l.startswith("http") or l.rstrip("/") in visti:
                continue
            ti = re.search(r"(?is)title\s*=\s*\"([^\"]+)\"", m[1])
            x = _testo(m[2]) + " " + (unescape(ti[1]) if ti else "")
            som = somiglia(titolo, x + " " + unquote(urlparse(l).path).replace("-", " "))
            if som >= .6 or (cig and (cig in x or cig.lower() in l.lower())):
                visti.add(l.rstrip("/")); coda.append((-20 - som, len(coda), l, prof)); continue
            if re.search(r"\.(?:pdf|zip|p7m|docx?|xlsx?|jpe?g|png)(?:$|\?)", l, re.I):
                continue
            # "Amministrazione trasparente" e "Bandi di gara" stanno spesso su un altro indirizzo (gestionale dell'ente): si segue solo il link con quel nome
            fuori = not urlparse(l).netloc.lower().split(":")[0].endswith(radice)
            if fuori and (prof > 1 or not any(re.search(reg, x.strip(), re.I) for _, reg in SEZIONI) or ALTROVE.search(l)):
                continue
            for v, reg in SEZIONI:
                if re.search(reg, x.strip(), re.I) or re.search(reg, urlparse(l).path.replace("-", " "), re.I):
                    visti.add(l.rstrip("/")); coda.append((-v + prof, len(coda), l, prof + 1)); break
            else:
                if prof and not fuori and re.search(r"[?&]page=\d|/page/\d|pagina", l, re.I) and prof < 4:
                    visti.add(l.rstrip("/")); coda.append((-3 + prof, len(coda), l, prof + 1))
    esamina(html, base, 0)
    t0 = time.time()
    while coda and n < max_pagine and time.time() - t0 < 200:
        coda.sort(); peso, _, l, prof = coda.pop(0); n += 1
        try:
            time.sleep(.6)
            st, hh, body, fu = get(l)
        except Exception:
            continue
        if st != 200:
            continue
        if body[:4] == b"%PDF":
            if peso <= -20:
                return [("file", unquote(urlparse(l).path.rsplit("/", 1)[-1]) or "documento.pdf", body)], passi + [l]
            continue
        h = body.decode("utf-8", "ignore")
        if buona(h, fu):
            f = link_file(h, fu)
            if f:
                return [("url", x) for x in f], passi + [fu]
            ponti = [x for x in re.findall(r"href=[\"'](https?://[^\"'#]+)", unescape(h)) if re.search(r"/gare/dettaglio|/tender/|PortaleAppalti|/procedure/codice|auctionDetail|/tenders/|trovabando|DettaglioProcedura|opportunity/detail|traspare\.com/(?:announcements|procedure)", x)]
            if ponti:
                return [("ponte", ponti[0])], passi + [fu]
        b = blocco_della_gara(h, fu, cig, titolo) if cig in h or somiglia(titolo, _testo(h)) >= .8 else []
        if b:
            return [("url", x) for x in b], passi + [fu]
        passi.append(fu); esamina(h, fu, max(1, prof))
    return [], passi


def empulia(cig, titolo, get):
    """EmPULIA: l'ente dà il link alla pagina iniziale; l'elenco pubblico dei bandi ha titolo e link "Vedi Dettaglio" (stessa famiglia di SardegnaCAT)."""
    base = "http://www.empulia.it/tno-a/empulia/Empulia/SitePages/Bandi%20di%20gara%20new.aspx"
    st, h, body, fu = get(base)
    if st != 200:
        return []
    prima = body.decode("utf-8", "ignore")

    def righe(html):
        """[(testo della riga, link al dettaglio)]"""
        out = []
        for x in re.split(r"(?i)<tr\b", html)[1:]:
            m = re.search(r"href=[\"']([^\"']*getdettaglio=yes[^\"']*)", x, re.I)
            if m:
                out.append((_testo("<tr" + x[:m.start() + 4000]), urljoin(fu, unescape(m[1]).replace(" ", "%20"))))
        return out
    def scegli(html):
        """Mette da parte i dettagli possibili; vero se il CIG è proprio in questo elenco."""
        for t, u in righe(html):
            if cig in t:
                cand.insert(0, u)
                return True
            if somiglia(titolo, t) >= .6:
                cand.append(u)
        return False
    cand = []
    PASSI[:] = [f"empulia: {len(righe(prima))} bandi a pagina 1"]
    if not scegli(prima):
        # le altre pagine si aprono solo con il pulsante della pagina (inviando il modulo a mano il portale risponde senza elenco)
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_context(user_agent=UA or None, locale="it-IT").new_page()
                try:
                    pg.goto(base, wait_until="domcontentloaded", timeout=60000)
                    for n in range(2, 16):
                        time.sleep(1.5)
                        l = pg.locator("a[href*='dgList$ctl01$ctl']").filter(has_text=re.compile(rf"^\s*{n}\s*$"))
                        if not l.count():
                            break
                        with pg.expect_navigation(wait_until="domcontentloaded", timeout=60000):
                            l.first.click()
                        html = pg.content()
                        PASSI.append(f"pagina {n}: {len(righe(html))} bandi")
                        if scegli(html):
                            break
                finally:
                    b.close()
        except Exception as e:
            PASSI.append(f"altre pagine non aperte: {type(e).__name__} {str(e)[:80]}")
    for u in cand[:4]:      # gare a più lotti: nell'elenco il CIG è vuoto, si controlla nel dettaglio
        st, h, body, fu2 = get(u)
        x = body.decode("utf-8", "ignore")
        if st == 200 and cig in x:
            l = link_file(x, fu2)
            PASSI.append(f"trovata: {u[-150:]}, allegati {len(l)}")
            return [("url", y) for y in l]
    return []


def cerca_cig(html, base, cig, titolo, get, profondita=2, max_pagine=12):
    """Il link ANAC porta spesso alla home o all'elenco bandi: cerca la pagina della gara tramite CIG o titolo."""
    parole = [w for w in re.findall(r"[a-zà-ù]{5,}", (titolo or "").lower())][:8]
    visti, coda = {base}, [(html, base, 0)]
    pagine = 0
    while coda and pagine < max_pagine:
        h, b, d = coda.pop(0)
        hs = unescape(h)
        anchors = re.findall(r"<a[^>]+href=[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", hs, re.I | re.S)
        # 1) link vicino al CIG o con molte parole del titolo
        migliori = []
        for href, testo in anchors:
            t = re.sub(r"<[^>]+>", " ", testo).lower()
            score = (10 if cig and (cig.lower() in t or cig.lower() in href.lower()) else 0) + sum(w in t for w in parole)
            if score >= 3:
                migliori.append((score, href))
        if cig and cig in hs and not migliori:
            i = hs.find(cig)
            vicino = re.findall(r"href=[\"']([^\"'#]+)[\"']", hs[max(0, i - 3000): i + 3000])
            migliori += [(5, x) for x in vicino if re.search(r"dettagli|bando|gara|procedur|avvis|announcement|tender", x, re.I)]
        for _, href in sorted(migliori, reverse=True)[:3]:
            u = urljoin(b, href)
            if u in visti:
                continue
            visti.add(u)
            st, hh, body, fu = get(u)
            pagine += 1
            if body[:4] == b"%PDF":
                return [("file", unquote(urlparse(u).path.rsplit("/", 1)[-1]) or "documento.pdf", body)]
            l = link_file(body.decode("utf-8", "ignore"), fu)
            if l:
                return [("url", x) for x in l]
        # 2) altrimenti segui le sezioni bandi/gare/appalti
        if d < profondita:
            for href, testo in anchors:
                t = re.sub(r"<[^>]+>", " ", testo).lower() + " " + href.lower()
                if re.search(r"bandi|gare|appalt|avvisi|procedure in corso|bandi di gara", t):
                    u = urljoin(b, href)
                    if u in visti or urlparse(u).netloc != urlparse(base).netloc:
                        continue
                    visti.add(u)
                    try:
                        st, hh, body, fu = get(u)
                        pagine += 1
                        if st == 200 and b"<" in body[:2000]:
                            coda.append((body.decode("utf-8", "ignore"), fu, d + 1))
                    except Exception:
                        continue
                    if pagine >= max_pagine:
                        break
    return []


def intercenter(url, get):
    """Intercent-ER: la scheda del bando ha un'API JSON pubblica (++api++) con l'elenco degli allegati."""
    m = re.search(r"BANDO_GARA_PORTALE@(\d+)", url)
    if not m:
        return []
    st, h, body, fu = get(f"https://intercenter.regione.emilia-romagna.it/trovabando/BANDO_GARA_PORTALE@{m.group(1)}")
    if st >= 400 or "/++api++/" in fu:
        return []
    api = fu.replace("emilia-romagna.it/", "emilia-romagna.it/++api++/", 1)
    st, h, body, _ = get(api, headers={"accept": "application/json"})
    if st != 200:
        return []
    d = ((json.loads(body).get("@components") or {}).get("intercenter-data") or {}).get("data") or {}
    alle = [a for a in d.get("allegati") or [] if a.get("url")]
    alle.sort(key=lambda a: _prio((a.get("descrizione") or "") + " " + (a.get("nome") or "")))
    return [("url", a["url"].replace(" ", "%20")) for a in alle]


class Riservata(Exception):
    """La scheda della gara non è pubblica: procedura a inviti, documenti solo agli invitati."""


def sitat(url, get):
    """SITAT Toscana (trasparenza delle gare START): la pagina è un'app che legge un servizio REST pubblico.
    Dal JSON prendo i link ai documenti e, se c'è, il numero della gara START (poi letta con l'API di START)."""
    m = re.search(r"uuid=([A-Za-z0-9_\-]+)", url)
    if not m:
        return []
    st, h, body, _ = get(f"https://webs.rete.toscana.it/sitat-app/rest/gestione-trasparenza-ms/v1/public/procedura?uuid={m.group(1)}",
                         headers={"accept": "application/json"})
    if st in (502, 503, 504):
        raise RuntimeError(f"SITAT {st}")      # servizio della Regione giù: temporaneo, da riprovare
    if st != 200 or body[:1] not in (b"{", b"["):
        return []
    testo = body.decode("utf-8", "ignore")
    gara = re.search(r"\b([0-9]{6}-20[0-9]{2})\b", testo)
    if gara:
        out = start_toscana(f"https://start.toscana.it/tendering/tenders/{gara.group(1)}/view/detail/1", get)
        if out:
            return out
    link = [u for u in re.findall(r"https?://[^\"'\s]+", testo) if re.search(r"(download|allegat|document|file|\.pdf|\.zip|\.p7m)", u, re.I)]
    return [("url", u) for u in dict.fromkeys(link)][:20]


def trova(url, cig, titolo, get):
    """Restituisce i documenti da scaricare per una gara."""
    if "webs.rete.toscana.it/sitat" in url:
        return sitat(url, get)
    if "intercenter.regione.emilia-romagna.it" in url and "BANDO_GARA_PORTALE@" in url:
        return intercenter(url, get)
    if "start.toscana.it" in url and "/tenders/" in url:
        return start_toscana(url, get)
    if "empulia.it" in url and "getdettaglio" not in url:
        return empulia(cig, titolo, get)
    st, h, body, fu = get(url)
    if st >= 400:
        raise PermissionError(f"HTTP {st}")
    if body[:4] == b"%PDF":
        return [("file", unquote(urlparse(fu).path.rsplit("/", 1)[-1]) or "documento.pdf", body)]
    # piattaforme TuttoGare/Asmecomm/Sicilia: la scheda di una gara a inviti rimanda subito alla home
    if "/gare/dettaglio.php" in url and len(body) < 400 and re.search(rb"refresh[^>]+index\.php", body, re.I):
        raise Riservata()
    html = body.decode("utf-8", "ignore")
    if cig and pagina_generica(fu, html, titolo) and not (cig in html and len(link_file(html, fu)) < 25 and len(set(re.findall(r"\b[AB][A-F0-9]{9}\b", html))) < 8):
        ELENCATI.clear()
        b = blocco_della_gara(html, fu, cig, titolo)
        el, passi = ([("url", x) for x in b], [fu]) if b else cerca_nel_sito(html, fu, cig, titolo, get)
        PASSI[:] = passi[-12:] or ["nessuna sezione bandi trovata nella pagina iniziale"]
        ELENCATI[:] = [x[1] for x in el if x[0] == "url"]
        if el and el[0][0] == "ponte":
            return trova(el[0][1], cig, titolo, get)
        return el
    links = link_file(html, fu)
    if links:
        return [("url", x) for x in links]
    return cerca_cig(html, fu, cig, titolo, get)


PASSI = []        # pagine visitate cercando la gara nel sito dell'ente (diagnosi)
