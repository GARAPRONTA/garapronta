"""Sezione "Ribasso nelle gare simili" della scheda (disegno del 21-22/12/2026, approvato da Pierfranco).

Ordine: numero grande -> distribuzione (puntini, oppure barre per numero di offerte nelle negoziate) -> tre riquadri ->
le gare una per una -> da sapere prima di offrire -> chi vince -> affidabilità e metodo in piccolo.
Solo dati: nessuna parola che consiglia un ribasso."""
import html
import json
import os
import re

MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
e = html.escape

CSS = """
.rb-big{font-size:52px;font-weight:700;letter-spacing:-.045em;line-height:1;margin:10px 0 8px;font-variant-numeric:tabular-nums}
.rb-plot{display:block;width:100%;max-width:440px;height:auto;margin:18px auto 0}
.rb-cap{font-size:12px;color:#86868b;text-align:center;margin-top:2px}
.rb-t{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:18px 0 0}
.rb-t div{background:#f5f5f7;border-radius:14px;padding:11px 13px;font-size:12px;color:#6e6e73;line-height:1.35}
.rb-t b{display:block;font-size:16px;color:#1d1d1f;letter-spacing:-.02em;line-height:1.25;margin-bottom:1px}
@media(max-width:560px){.rb-t{grid-template-columns:1fr 1fr} .rb-t div:last-child:nth-child(odd){grid-column:1/-1}}
.rb-h{font-size:17px;margin:26px 0 8px}
.rb-r{display:flex;gap:14px;align-items:center;padding:13px 0;border-top:1px solid #f0f0f3}
.rb-l{flex:1;min-width:0;font-size:12px;color:#86868b;line-height:1.4;overflow-wrap:anywhere}
.rb-l strong{display:block;font-size:14px;font-weight:600;color:#1d1d1f;line-height:1.35;margin:2px 0}
.rb-l span{color:#3a3a3c;font-weight:500}
.rb-p{font-size:19px;font-weight:700;letter-spacing:-.03em;white-space:nowrap;font-variant-numeric:tabular-nums}
.rb-m>summary{cursor:pointer;list-style:none;text-align:center;padding:12px;border-radius:14px;background:#f5f5f7;color:#007aff;font-weight:600;font-size:14px;margin-top:4px}
.rb-m[open]>summary{display:none}
.rb-n{background:#fff8ec;border-radius:16px;padding:14px 16px;font-size:14px;line-height:1.5}
.rb-n p{font-size:14px} .rb-n p+p{margin-top:9px} .rb-n a{color:#007aff;text-decoration:none;font-weight:600}
.rb-b{display:grid;grid-template-columns:104px 1fr 58px;gap:10px;align-items:center;font-size:13px;margin-top:11px}
.rb-b i{display:block;height:12px;border-radius:0 6px 6px 0;background:#007aff}
.rb-b b{text-align:right;font-size:15px;font-variant-numeric:tabular-nums}
.rb-f{font-size:12px;color:#86868b;line-height:1.5;margin-top:22px}
.rb-f summary{cursor:pointer;list-style:none;color:#007aff;font-weight:600;font-size:13px;margin-top:6px} .rb-f p{font-size:12px;margin-top:6px}
"""


def pc(x):
    """21.0 -> '21%', 21.18 -> '21,18%'."""
    x = round(float(x), 2)
    return (f"{x:.2f}".rstrip("0").rstrip(".")).replace(".", ",") + "%"


def num(x):
    x = round(float(x), 1)
    return (f"{x:.1f}".rstrip("0").rstrip(".")).replace(".", ",")


# ------------------------------------------------------------------ testi leggibili
_ATT = (r"lavori|intervent[oi]|opere|manutenzion[ei]|realizzazione|ristrutturazione|riqualificazione|rifacimento|ripristino|"
        r"adeguamento|ampliamento|costruzione|completamento|consolidamento|efficientamento|recupero|restauro|risanamento|"
        r"messa in sicurezza|miglioramento|rigenerazione|valorizzazione|demolizione|sistemazione|installazione|sostituzione|asfaltatura")
_BURO = re.compile(r"procedura|affidamento|appalto|\bgara\b|pnrr|p\.n\.r\.r|missione|component[ei]|investimento|\bart\b|d\.? ?lgs|\bs\.?u\.?a\.?\b|"
                   r"centrale di committenza|manifestazion[ei] d|proposta di|finanza di progetto|accordo quadro|finanziat|next ?generation|determina", re.I)
_CODA = re.compile(r"\s*[-–,.(\"'“]*\s*(?:finanziat[oaie]\b.*|pnrr\b.*|p\.n\.r\.r\..*|next ?generation.*|(?:cod\w*\.? )?(?:cup|cig)\b.*|"
                   r"ai sensi (?:del|dell['’ ]).*|importo (?:a base|complessivo|totale).*|missione \d.*)$", re.I)


def accenti(t):
    """ANAC pubblica alcuni testi senza accenti e apostrofi: si rimettono solo dove non c'è dubbio."""
    t = re.sub(r"\b([Dd]ell|DELL)(?=[aeiouAEIOU]\w{3,})", r"\1'", t)
    t = re.sub(r"\b([Aa]ll|ALL|[Nn]ell|NELL|[Ss]ull|SULL)(?=(?:intervent|immobil|intern|area\b|aree\b|estern|edific|impiant|ambit|art\b|affidament))", r"\1'", t, flags=re.I)
    t = re.sub(r"\b([Dd]ell|DELL|[Aa]ll|ALL)(?=art\b)", r"\1'", t)
    t = re.sub(r"\b([Ll])(?=affidament|AFFIDAMENT)", r"\1'", t)
    t = re.sub(r"\b(comunit|attivit|viabilit|funzionalit|mobilit|qualit|universit|localit|unit|sanit|citt|criminalit|povert|disabilit|marginalit|capacit|accessibilit|sostenibilit)(?=[ ,.;)]|$)",
               lambda m: m.group(1) + ("À" if m.group(1).isupper() else "à"), t, flags=re.I)
    return re.sub(r"(?<=\w)[aA]'(?=[ ,.;)]|$)", lambda m: "à" if m.group(0)[0] == "a" else "À", t)


_COM = {}
_NON_COMUNI = set("viale norma opera sostegno ponte posta contrada calcio medicina loculi ponti castro cavallino canale musei augusta badia fonte sesto scala "
                  "montagna martello fondi campagna grado onore prato massa argenta fermo sacco locana vittoria cascina valenza porto torre re lozzo".split())


def _maiuscole(t):
    """Nomi dei comuni, sigle delle strade e numeri romani: 'sp 43 a pontedera, ii lotto' -> 'SP 43 a Pontedera, II lotto'."""
    if "n" not in _COM:
        try:
            _COM["n"] = {k.upper() for k in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "comuni_regioni.json"))) if len(k) > 3}
        except Exception:
            _COM["n"] = set()
    nomi, w = _COM["n"], t.split(" ")
    piccole = {"di", "del", "della", "dei", "degli", "delle", "in", "a", "al", "d", "la", "sul", "sulla", "nel", "e"}
    i = 0
    while i < len(w):
        for n in (4, 3, 2, 1):
            pezzo = w[i:i + n]
            nudo = " ".join(pezzo).strip(" ,.;:()'\"-–…")
            if len(pezzo) < n or nudo.upper() not in nomi:
                continue
            prima = " ".join(w[max(0, i - 2):i]).lower()
            if n == 1 and (len(nudo) < 4 or (nudo.lower() in _NON_COMUNI and not prima.endswith("comune di")) or
                           not re.search(r"(?:^|\s)(?:a|ad|di|in|tra|e|da|per|-|–|frazione|località|provincia|stadio|ospedale)$", prima)):
                continue
            w[i:i + n] = [re.sub(r"[a-zà-ü]+", lambda m: m.group(0) if m.group(0) in piccole and j else m.group(0).capitalize(), x, flags=re.I) for j, x in enumerate(pezzo)]
            i += n - 1
            break
        i += 1
    t = " ".join(w)
    t = re.sub(r"\b(pnrr|erp|rsa|fsc|fesr|pnc|ups|led|com/coc|ata|iacp|ater|coc|cpi|mtb|ssn|usl|asl|ausl|av|ac|anas|rfi)\b", lambda m: m.group(0).upper(), t)
    t = re.sub(r"\b(ss\.? ?pp|s\.? ?p|s\.? ?s|s\.? ?r|s\.? ?c)\.?(?= ?(?:n\.? ?|nn\.? ?)?\d)", lambda m: re.sub(r"[ .]", "", m.group(0)).upper(), t, flags=re.I)
    t = re.sub(r"\b(ii|iii|iv|vi|vii|viii|ix)\b", lambda m: m.group(0).upper(), t)
    t = re.sub(r"\bN\. (?=\d)", "n. ", t)
    t = re.sub(r"\((\w\w)\)", lambda m: "(" + m.group(1).upper() + ")", t)
    return re.sub(r":(?=[a-zà-ü])", ": ", t)


def titolo_breve(oggetto, pulito, massimo=80):
    """Cosa si fa, senza la formula burocratica davanti (procedura, articoli, PNRR) e senza codici in coda."""
    t = re.sub(r"\s+", " ", accenti(oggetto or "")).strip()
    t0 = t
    ult = [m for m in re.finditer(r"affidamento\s+(?:dei\s+(?:seguenti\s+)?lavori|delle\s+opere)\s+(?:di|per|relativ[io]\s+a\w*['’]?)\s*", t, re.I)
           if len(t) - m.end() > 25]
    if ult:                                      # "...beni confiscati...: per l'affidamento dei lavori di RISTRUTTURAZIONE..." -> da qui
        t = t[ult[-1].end():]
    for _ in range(4):                          # salta la burocrazia fino alla prima parola che dice il lavoro
        m = re.search(rf"\b(?:{_ATT})\b", t, re.I)
        if m and m.start() > 0 and _BURO.search(t[:m.start()]):
            t = t[m.start():]
        r = re.sub(r"^(?:lavori|opere|intervent[oi]|esecuzione)\s+(?:di cui al\w*\b.*?\b(?:per|di)\s+|necessari\w* (?:per|a)\w*\s+|relativ[io] a\w*['’]?\s*|"
                   r"inerenti\s+\w+['’]?\s*|dei\s+lavori\s+|di\s+|per\s+(?:la\s+|il\s+|l['’]\s*|le\s+|i\s+)?)(?=\w{4,})", "", t, count=1, flags=re.I)
        if r == t:
            break
        if len(r) > 12:
            t = r
    r = _CODA.sub("", t)
    if len(r) > 18:
        t = r
    t = re.sub(r",?\s*\b\d{5}\s+[A-Za-zÀ-ÿ' ]{3,30}\([A-Z]{2}\)\s*$", "", t)
    t = pulito(t).strip(" .,-–:;\"'“”") or pulito(oggetto)
    if re.match(r"(?:lavori )?(?:di )?cui (?:al|in)|(?:i )?lavori$|opere$", t, re.I) or len(t) < 6:
        return "Lavori (oggetto non descritto)"
    t = _maiuscole(t)
    via = ""
    if len(t) > massimo:
        m = re.search(r"\b(?:via|viale|piazza|piazzale|corso|strada|contrada|largo)\s+(?!di\b|del\b|e\b|statale|provincial|comunal|extraurb)[^,;.()\-–]{3,28}(?:,?\s*(?:n\.?\s*)?\d+)?", t, re.I)
        if m and m.end() > massimo:
            via = re.sub(r"\s+(?:n\.?|per|angolo|ang|in|e|ed|di|nel|a|ad|presso|sit\w)\b.*$", lambda k: (" " + re.search(r"\d+", k.group(0)).group(0)) if re.match(r"\s+n\.?\s*\d", k.group(0), re.I) else "", m.group(0), flags=re.I).strip(" ,'\"")
            via = " ".join(x if j == 0 or x.lower() in ("di", "del", "della", "dei", "delle", "e") else x[:1].upper() + x[1:] for j, x in enumerate(via.split(" ")))
            via = re.sub(r"(?:\s+[A-Za-z])+$", "", via)
            via = via[:1].lower() + via[1:]
            if len(via) > 30 or re.search(rf"\b(?:{_ATT})\b", via, re.I) or len(via.split()) < 2:
                via = ""
            else:
                massimo = 60
        t = t[:massimo].rsplit(" ", 1)[0]
        t = re.sub(r"(?:[\s,;:\-–(]+(?:di|d|a|da|in|con|su|per|tra|e|ed|o|il|lo|la|i|gli|le|l|un|una|del|dello|della|dei|degli|delle|dell|al|allo|alla|ai|"
                   r"agli|alle|all|dal|dallo|dalla|dai|dagli|dalle|dall|nel|nella|nei|nelle|nell|sul|sulla|sui|sulle|presso|sito|sita|ex|n\.?|via)['’]?)+$", "", t, flags=re.I).strip(" ,.;:-–(") + "…" + (f" ({via})" if via else "")
    return t[:1].upper() + t[1:]


_FORME = [(r"SOCIET[AÀ]['’]?\s+A\s+RESPONSABILIT[AÀ]['’]?\s+LIMITATA\s+SEMPLIFICATA|\bS\.?\s?R\.?\s?L\.?\s?S\.?(?=$|[\s,)])", "S.r.l.s."),
          (r"SOCIET[AÀ]['’]?\s+CONSORTILE\s+A\s+(?:RESPONSABILIT[AÀ]['’]?\s+LIMITATA|R\.?\s?L\.?)|\bS\.?\s?C\.?\s?A?\.?\s?R\.?\s?L\.?(?=$|[\s,)])", "S.c.a r.l."),
          (r"SOCIET[AÀ]['’]?\s+A\s+RESPONSABILIT[AÀ]['’]?\s+LIMITATA|\bS\.?\s?R\.?\s?L\.?(?=$|[\s,)])", "S.r.l."),
          (r"SOCIET[AÀ]['’]?\s+(?:CONSORTILE|COOPERATIVA)\s+PER\s+AZIONI|\bS\.?\s?C\.?\s?P\.?\s?A\.?(?=$|[\s,)])", "S.c.p.A."),
          (r"SOCIET[AÀ]['’]?\s+PER\s+AZIONI|\bS\.?\s?P\.?\s?A\.?(?=$|[\s,)])", "S.p.A."),
          (r"SOCIET[AÀ]['’]?\s+IN\s+NOME\s+COLLETTIVO|\bS\.?\s?N\.?\s?C\.?(?=$|[\s,)])", "S.n.c."),
          (r"SOCIET[AÀ]['’]?\s+IN\s+ACCOMANDITA\s+SEMPLICE|\bS\.?\s?A\.?\s?S\.?(?=$|[\s,)])", "S.a.s."),
          (r"SOCIET[AÀ]['’]?\s+COOPERATIVA|\bSOC\.?\s?COOP\.?(?=$|[\s,)])", "Soc. coop.")]


def impresa(nome):
    """Una impresa in maiuscoletto leggibile: 'IANDOLO SOCIETA' A RESPONSABILITA' LIMITATA' -> 'Iandolo S.r.l.'."""
    n = re.sub(r"\s+", " ", nome or "").strip()
    n = re.sub(r"\s*[-,–(]?\s*\b(?:o\s+(?:pi[uù]\s+)?brevemente|in\s+breve|(?:o\s+)?in\s+forma\s+abbreviata|abbreviabil\w*|in\s+sigla|siglabile|SOCIET[AÀ]['’]?\s+BENEFIT)\b(?=.*S\.?R\.?L|.*)(?:(?<=BENEFIT)|.*$)", "", n, flags=re.I).strip() or n
    segni = {}
    for i, (rx, breve) in enumerate(_FORME):
        n, k = re.subn(rx, f"\x00{i}\x00", n, flags=re.I)
        if k:
            segni[f"\x00{i}\x00"] = breve
    fuori = []
    for w in n.split(" "):
        if "\x00" in w:
            fuori.append(w)
        elif w.isupper() and ((w.count(".") >= 2 and len(w.replace(".", "")) <= 5) or (len(w) <= 3 and not re.search(r"[AEIOU]", w))):
            fuori.append(w)                     # sigle: C.F.C., G.M.P., BTB
        elif w.lower() in ("di", "e", "del", "della", "dei", "degli", "delle", "a", "in", "per", "da", "ed", "o") and fuori:
            fuori.append(w.lower())
        else:
            fuori.append(re.sub(r"[A-Za-zÀ-ÿ]+", lambda m: m.group(0).capitalize(), w))
    n = re.sub(r"\bF\.\s?Lli\b", "F.lli", " ".join(fuori))
    for s, breve in segni.items():
        n = n.replace(s, breve)
    n = re.sub(r"\s*[-,–]?\s*(S\.r\.l\.s?\.?|S\.p\.A\.|S\.c\.p\.A\.|S\.n\.c\.|S\.a\.s\.|S\.c\.a r\.l\.|Soc\. coop\.)", r" \1", n)
    n = re.sub(r"(\b\S+(?: coop\.| r\.l\.)?) \1(?=$|\s)", r"\1", n).strip(" -,–")
    if len(n) > 62:
        n = n[:60].rsplit(" ", 1)[0] + "…"
    return n


def vincitore(v, pubblico):
    """Il primo nome, e quante altre in raggruppamento."""
    parti = [x.strip() for x in pubblico(v or "").split(" + ") if x.strip() and not re.search(r"inesistente|non (?:disponibile|presente)|^n\.?d\.?$", x, re.I)]
    if not parti:
        return ""
    altre = len(parti) - 1
    return impresa(parti[0]) + ("" if not altre else " con un'altra impresa" if altre == 1 else f" con altre {altre} imprese")


# ------------------------------------------------------------------ disegni
def puntini(valori, centro):
    """Ogni punto è una gara. Scala uguale per tutte le schede (0-40%), così 'ammucchiati' e 'sparsi' si vedono davvero."""
    fine = 40 if max(valori) <= 40 else 60
    X0, X1, D = 14, 326, 11.5
    def x(v):
        return X0 + (X1 - X0) * v / fine
    messi = []                                 # posizione vera; se due punti si toccano, il secondo sale
    for v in sorted(valori, key=lambda v: (abs(v - centro), v)):
        cx, y = x(v), .5
        while any((cx - a) ** 2 + ((y - b) * D) ** 2 < (D - .3) ** 2 for a, b in messi):
            y += .25
        messi.append((cx, y))
    base = 26 + max(4.5, max(b for _, b in messi) + .5) * D
    s = [f'<svg class="rb-plot" viewBox="0 0 340 {base + 24:.0f}" role="img" aria-label="Ribassi delle gare simili: da {pc(min(valori))} a {pc(max(valori))}, valore {pc(centro)}">']
    s.append(f'<line x1="{X0}" x2="{X1}" y1="{base:.1f}" y2="{base:.1f}" stroke="#d2d2d7" stroke-width="1.5"/>')
    for t in range(0, fine + 1, 10):
        s.append(f'<line x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{base:.1f}" y2="{base + 4:.1f}" stroke="#d2d2d7"/>'
                 f'<text x="{x(t):.1f}" y="{base + 17:.1f}" font-size="10.5" fill="#86868b" text-anchor="middle">{t}%</text>')
    cx = x(centro)
    anc, tx = ("start", max(cx, X0)) if cx < 40 else ("end", min(cx, X1)) if cx > 300 else ("middle", cx)
    s.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="18" y2="{base:.1f}" stroke="#007aff" stroke-width="2"/>'
             f'<text x="{tx:.1f}" y="12" font-size="12" font-weight="700" fill="#007aff" text-anchor="{anc}">{pc(centro)}</text>')
    s += [f'<circle cx="{a:.1f}" cy="{base - D * b - 1:.1f}" r="{D / 2 - .6:.1f}" fill="#1d1d1f"/>' for a, b in messi] + ["</svg>"]
    return "".join(s) + '<div class="rb-cap">Ogni punto è una gara</div>'


def sale(scenari):
    """Le barre servono solo se il ribasso cresce davvero con le offerte: altrimenti direbbero una cosa non vera."""
    m = [x["med"] for x in scenari or []]
    return len(m) >= 3 and all(b >= a * .97 for a, b in zip(m, m[1:])) and m[-1] >= m[0] * 1.3


def barre(scenari):
    mx = max(x["med"] for x in scenari) or 1
    r = "".join(f'<div class="rb-b"><span>{e(x["quando"])}</span><i style="width:{max(3, x["med"] / mx * 100):.0f}%"></i><b>{pc(x["med"])}</b></div>' for x in scenari)
    return (f'<h3 class="rb-h">Se offrono in tanti, il ribasso sale</h3>{r}'
            '<p class="rb-cap" style="margin-top:10px">Ribasso di chi ha vinto, per numero di offerte. Quante saranno, prima della gara non si sa.</p>')


def righe_gare(gare, aiuti, mostra_ente=True):
    """5 righe in vista, le altre con un tocco."""
    def riga(x):
        d = x.get("d") or ""
        mese = f"{MESI[int(d[5:7]) - 1]} {d[:4]}" if re.match(r"\d{4}-\d\d", d) else d
        sopra = " · ".join(e(y) for y in ((aiuti["ente"](x.get("ente") or "") if mostra_ente else ""), mese) if y)
        v = vincitore(x.get("v"), aiuti["pubblico"])
        o = x.get("o")
        sotto = " · ".join(y for y in (e(aiuti["euro"](x["i"])) if x.get("i") else "", (f"{o} offert{'a' if o == 1 else 'e'}" if o else ""),
                                       f"vinta da <span>{e(v)}</span>" if v else "") if y)
        return (f'<div class="rb-r"><div class="rb-l">{sopra}<strong>{e(titolo_breve(x.get("g"), aiuti["pulito"]))}</strong>{sotto}</div>'
                f'<div class="rb-p">{pc(x["r"])}</div></div>')
    R = [riga(x) for x in gare]
    if len(R) <= 6:
        return "".join(R)
    return "".join(R[:5]) + f'<details class="rb-m"><summary>Mostra le altre {len(R) - 5}</summary>{"".join(R[5:])}</details>'


# ------------------------------------------------------------------ pezzi di testo
def riquadri(voci):
    return '<div class="rb-t">' + "".join(f"<div><b>{e(a)}</b>{e(b)}</div>" for a, b in voci) + "</div>" if voci else ""


def soglia(st, rq):
    """('si'|'no'|None, metodo) dai documenti: prima la lettura dedicata, poi quella dei requisiti."""
    s = (st or {}).get("soglia") or {}
    if s.get("esclusione_automatica") in ("si", "no"):
        return s["esclusione_automatica"], s.get("metodo")
    x = (rq or {}).get("esclusione") or {}
    return ("si", x.get("metodo")) if x.get("si") else (None, None)


def da_sapere(resta, ea, crit, contesa, aiuti):
    p = []
    if crit == "oepv":
        p.append("<b>Offerta più vantaggiosa</b>: il prezzo è solo una parte del punteggio, conta anche l'offerta tecnica.")
    if ea == "si":
        p.append("<b>Esclusione automatica</b>: se arrivano almeno 5 offerte, chi ribassa oltre la soglia di anomalia è escluso. La soglia dipende dai ribassi di tutti.")
    elif ea == "no" and crit != "oepv":
        p.append("<b>Niente esclusione automatica</b>: le offerte troppo basse vengono verificate una per una.")
    if resta.get("q_fissa"):
        eu = aiuti["euro"](resta["euro_mano"]) + " " if resta.get("euro_mano") else ""
        t = f"<b>Manodopera {eu}({num(resta['q_fissa'])}% dei lavori)</b>: per il codice resta fuori dall'importo ribassabile (art. 41, comma 14)"
        p.append(t + (', ma qui i documenti non dicono tutti la stessa cosa. <a href="#chiarire">Vedi «Da chiarire»</a>' if contesa else
                      ", salvo dimostrare un'organizzazione più efficiente."))
    if resta.get("diff") is not None and resta.get("verificato"):
        d = resta["diff"]
        cop = f" (confronto sul {num(round(resta['coperto']))}% dell'importo)" if resta.get("coperto") else ""
        if abs(d) < 1:
            p.append(f"<b>Prezzi del progetto in linea con il prezzario</b> in vigore{cop}.")
        elif d < 0:
            p.append(f"<b>Prezzi del progetto {num(abs(d))}% sotto il prezzario</b> in vigore{cop}: a parità di ribasso ti resta meno margine.")
        else:
            p.append(f"<b>Prezzi del progetto {num(d)}% sopra il prezzario</b> in vigore{cop}: a parità di ribasso ti resta più margine.")
    return ('<h3 class="rb-h">Da sapere prima di offrire</h3><div class="rb-n">' + "".join(f"<p>{x}</p>" for x in p) + "</div>") if p else ""


def chi_vince(co, aiuti):
    if not co:
        return ('<h3 class="rb-h">Chi vince da queste parti</h3><p class="uff">Negli ultimi 3 anni non risultano almeno 4 gare aggiudicate della stessa '
                'categoria da questo ente o nella sua provincia: non c\'è uno storico dei vincitori.</p>')
    top, n = co.get("top") or [], co["n"]
    tit = "Chi vince da questo ente" if co["livello"] == "E" else f"Chi vince {co['dove']}"
    dv = co.get("diversi") or 0
    t = f"Ultimi 3 anni, <b>{n} gare {e(co['cat'])}</b>"
    t += f" e {dv} {'impresa vincitrice' if dv == 1 else 'imprese vincitrici diverse'}." if dv else "."
    if top:
        m = top[0]["n"]
        nomi = [f"<b>{e(vincitore(x['v'], aiuti['pubblico']))}</b>" for x in top if x["n"] == m]
        if m >= 2:
            t += f" Chi ha vinto di più: {nomi[0] if len(nomi) == 1 else ', '.join(nomi[:-1]) + ' e ' + nomi[-1]} ({m} gare{' a testa' if len(nomi) > 1 else ''})."
        else:
            t += " Nessuna ha vinto più di una volta."
    return f'<h3 class="rb-h">{e(tit)}</h3><p class="uff">{t}</p>'


# ------------------------------------------------------------------ la sezione
def sezione(st, co, rq, resta, contesa, aiuti):
    gm = st["gemelle"]
    G, crit, proc = gm["simili"], gm.get("crit"), gm.get("proc")
    media = gm.get("stat") == "media"
    n, stesso = len(G), sum(1 for x in G if x.get("stesso_ente"))
    prtxt = {"aperta": "gare aperte", "negoziata": "gare negoziate", "ristretta": "gare ristrette"}.get(proc, "gare")
    crtxt = {"prezzo": " al prezzo più basso", "oepv": " con offerta più vantaggiosa"}.get(crit, "")
    km = gm.get("raggio_km")
    lont = "" if km is None else "metà nello stesso comune o in quelli accanto" if km < 8 else f"metà entro {km} km"
    dove = ("tutte di questo ente" if stesso == n else f"{stesso} su {n} di questo ente" if stesso * 2 >= n else
            ", ".join(y for y in (f"{stesso} di questo ente" if stesso > 1 else "una di questo ente" if stesso else "", lont) if y))
    cat = f"categoria {st['cat'].replace(' ', '')}" if gm.get("stessa_categoria") else f"poche in {st['cat'].replace(' ', '')}, quindi anche altre categorie"
    sub = (f"{'Ribasso medio' if media else 'Valore centrale'} delle <b>{n} gare già aggiudicate più simili</b> a questa: {prtxt}{crtxt}, {e(cat)}, "
           f"scelte per importo, tipo di lavoro e distanza" + (f" ({dove})" if dove else "") + ".")
    ea, met = soglia(st, rq)
    voci = [(f"{pc(gm['min'])[:-1]} – {pc(gm['max'])}", "minimo e massimo")]
    if st.get("off"):
        voci.append((f"{st['off']} offert{'a' if st['off'] == 1 else 'e'}", "di solito"))
    if ea == "si":
        voci.append(("Esclusione automatica", {"A": "metodo A", "B": "metodo B", "C": "metodo C", "sorteggio": "metodo a sorteggio"}.get(met or "", "offerte anomale")))
    elif ea == "no" and crit != "oepv":
        voci.append(("Nessuna esclusione", "automatica delle anomale"))
    con_barre = proc == "negoziata" and sale(gm.get("scenari"))
    disegno = barre(gm["scenari"]) if con_barre else puntini([x["r"] for x in G], gm["med"])
    if gm["p75"] - gm["p25"] > 8:
        disegno += '<p class="uff" style="margin-top:12px"><b>Ribassi molto diversi tra loro</b>: il numero in alto da solo dice poco, guarda le singole gare.</p>'
    err, em = gm.get("errore_storico"), gm.get("errore_mediano")
    if err and crit:
        aff = (f"Prova sulle gare del 2025, usando per ognuna solo quelle aggiudicate prima: il ribasso vero si è scostato da questo valore di {num(err)} punti in media"
               + (f", metà delle volte meno di {num(em)}" if em else "") + ".")
        if err > 5:
            aff = "Dato poco preciso per questo tipo di gara. " + aff
    else:
        aff = "Dato poco preciso: il criterio di aggiudicazione non risulta dai documenti, quindi il confronto mescola gare al prezzo più basso e a offerta più vantaggiosa."
    come = (f"Prendiamo le gare di lavori già aggiudicate dal 2023, con la stessa procedura{' e lo stesso criterio' if crit else ''}, e le ordiniamo per somiglianza: "
            f"categoria SOA, distanza, stesso ente, importo, tipo di lavoro. Il numero in alto è "
            + ("la media" if media else "il valore centrale: metà delle gare sta sopra, metà sotto") + f" delle prime {n}, quelle elencate qui."
            + (" Le barre per numero di offerte usano fino a 200 gare simili." if con_barre else ""))
    return (f'<div class="card" id="ribasso"><h2 style="margin-top:0;color:#007aff">Ribasso nelle gare simili</h2>'
            f'<div class="rb-big">{pc(gm["med"])}</div><p class="uff">{sub}</p>{disegno}{riquadri(voci)}'
            f'<h3 class="rb-h">Le {n} gare</h3>{righe_gare(G, aiuti)}'
            f'{da_sapere(resta, ea, crit, contesa, aiuti)}{chi_vince(co, aiuti)}'
            f'<div class="rb-f">{aff} Sono dati del passato, non una previsione.'
            f'<details><summary>Come lo calcoliamo ›</summary><p>{come}</p></details>'
            f'<p>Fonte: Banca dati nazionale dei contratti pubblici, ANAC (CC BY-SA 4.0).</p></div></div>')


def sezione_fasce(st, co, rq, resta, contesa, aiuti, ente, anni):
    """Riserva quando le gare gemelle non bastano: numeri per ente/provincia/regione e fascia d'importo."""
    ea, met = soglia(st, rq)
    voci = [(f"{pc(st['p25'])[:-1]} – {pc(st['p75'])}", "metà delle gare"), (f"{st['n']} gare", "nel confronto")]
    if st.get("off"):
        voci.append((f"{round(st['off'])} offerte", "in media"))
    ult = st.get("ultime") or (st.get("ente_poche") or {}).get("ultime") or []
    return (f'<div class="card" id="ribasso"><h2 style="margin-top:0;color:#007aff">Ribasso nelle gare simili</h2>'
            f'<div class="rb-big">{pc(st["med"])}</div><p class="uff">Valore centrale di {e(st.get("descr", ""))} ({e(anni)}): metà delle gare sta sopra, metà sotto.</p>'
            f'{riquadri(voci)}' + (f'<h3 class="rb-h">Le ultime gare {e(st["cat"])} di {e(ente)}</h3>{righe_gare(ult, aiuti, False)}' if ult else "")
            + f'{da_sapere(resta, ea, None, contesa, aiuti)}{chi_vince(co, aiuti)}'
            f'<div class="rb-f">Sono dati del passato, non una previsione.<p>Fonte: Banca dati nazionale dei contratti pubblici, ANAC (CC BY-SA 4.0).</p></div></div>')
