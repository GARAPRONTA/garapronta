"""Sezione "Ribasso nelle gare simili" della scheda (secondo disegno, 22/12/2026, approvato da Pierfranco).

Ordine: numero grande (o la forchetta, se i ribassi sono sparsi) -> etichetta -> barra sottile -> una frase -> barre per numero
di offerte (solo negoziate, solo se il ribasso sale) -> le gare in elenco, 4 in vista -> fatti da toccare -> metodo in piccolo.
Solo dati: nessuna parola che consiglia un ribasso."""
import html
import json
import os
import re

MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
e = html.escape

CSS = """
#ribasso{padding:26px 24px}
.rb-k{font-size:15px;font-weight:600;color:#6e6e73;margin:0;letter-spacing:-.01em}
.rb-big{font-size:68px;font-weight:700;letter-spacing:-.055em;line-height:1;margin:6px 0 13px;font-variant-numeric:tabular-nums;white-space:nowrap}
.rb-big small{display:inline;margin:0;font-size:.55em;letter-spacing:-.02em;font-weight:600;color:#86868b}
.rb-big.due{font-size:min(56px,14.2vw)} .rb-big.lungo{font-size:min(50px,12.4vw)}
.rb-et{display:inline-block;font-size:13px;font-weight:600;border-radius:99px;padding:6px 12px}
.rb-et.v{background:#e8f7ee;color:#1a7f45} .rb-et.g{background:#fff6e0;color:#8a6100} .rb-et.d{background:#fff0e6;color:#b4490b}
.rb-tr{position:relative;height:14px;border-radius:9px;background:#f0f0f3;margin:26px 6px 8px}
.rb-tr u{position:absolute;top:0;bottom:0;border-radius:9px;background:#cfe4ff}
.rb-tr i{position:absolute;top:1px;width:12px;height:12px;margin-left:-6px;border-radius:50%;background:#007aff;opacity:.45}
.rb-sc{display:flex;justify-content:space-between;font-size:11px;color:#86868b}
.rb-s{font-size:15px!important;line-height:1.5;color:#3a3a3c;margin:14px 0 0!important}
.rb-h{font-size:18px;letter-spacing:-.02em;margin:30px 0 4px}
.rb-r{display:flex;gap:14px;padding:14px 0;border-bottom:1px solid #f0f0f3}
.rb-p{width:80px;flex:none;font-size:20px;font-weight:700;letter-spacing:-.03em;line-height:1.2;font-variant-numeric:tabular-nums}
.rb-x{flex:1;min-width:0;font-size:12.5px;line-height:1.45;color:#6e6e73;overflow-wrap:anywhere}
.rb-x strong{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;font-size:14px;font-weight:600;color:#1d1d1f;line-height:1.35;margin-bottom:1px}
.rb-x span{display:block} .rb-x .v{color:#3a3a3c;font-weight:500}
.rb-m>summary,.rb-c>summary{cursor:pointer;list-style:none;color:#007aff;font-weight:600;font-size:15px;padding:14px 0 0}
.rb-m>summary::-webkit-details-marker,.rb-q>summary::-webkit-details-marker,.rb-c>summary::-webkit-details-marker{display:none}
.rb-m[open]>summary{display:none}
.rb-q{border-bottom:1px solid #f0f0f3}
.rb-q>summary{cursor:pointer;list-style:none;display:flex;justify-content:space-between;align-items:center;gap:12px;font-size:15px;font-weight:500;line-height:1.4;padding:13px 0}
.rb-q>summary::after{content:"";flex:none;width:7px;height:7px;margin-right:4px;border:solid #b0b0b5;border-width:0 2px 2px 0;transform:rotate(-45deg);transition:transform .2s}
.rb-q[open]>summary::after{transform:rotate(45deg)}
.rb-q p{font-size:14px;line-height:1.5;color:#6e6e73;padding:0 0 14px} .rb-q a{color:#007aff;text-decoration:none;font-weight:600}
.rb-b{display:grid;grid-template-columns:104px 1fr 62px;gap:10px;align-items:center;font-size:13px;margin-top:11px}
.rb-b i{display:block;height:12px;border-radius:0 6px 6px 0;background:#007aff}
.rb-b b{text-align:right;font-size:15px;font-variant-numeric:tabular-nums}
.rb-f{font-size:12px;color:#86868b;line-height:1.5;margin-top:20px} .rb-f p{font-size:12px;margin-top:6px}
.rb-c>summary{font-size:13px;padding:6px 0 0}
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


def titolo_breve(oggetto, pulito, massimo=58):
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
                massimo = max(24, massimo - len(via) - 3)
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
def vicinanza(p25, p75):
    """Quanto sono vicini i ribassi: distanza fra il primo e il terzo quarto delle gare. Descrive i dati, non consiglia."""
    d = p75 - p25
    return ("v", "Ribassi molto vicini tra loro") if d <= 2 else ("g", "Ribassi abbastanza vicini") if d <= 8 else ("d", "Ribassi molto diversi tra loro")


def barra(valori):
    """Ogni punto è una gara. Scala uguale per tutte le schede (0-40%, 0-60% se serve): vicine e sparse si vedono davvero."""
    fine = 40 if max(valori) <= 40 else 60 if max(valori) <= 60 else 100
    x = lambda v: v / fine * 100
    lo, hi = min(valori), max(valori)
    return (f'<div class="rb-tr" role="img" aria-label="Ribassi delle gare simili, da {pc(lo)} a {pc(hi)}">'
            f'<u style="left:calc({x(lo):.2f}% - 7px);width:calc({x(hi - lo):.2f}% + 14px)"></u>'
            + "".join(f'<i style="left:{x(v):.2f}%"></i>' for v in sorted(valori))
            + f'</div><div class="rb-sc"><span>0%</span><span>{fine // 2}%</span><span>{fine}%</span></div>')


def uno(x):
    """Un decimale: 21.89 -> '21,9'. Sotto l'1% due decimali, per non scrivere 0,1 quando è 0,08."""
    return pc(x)[:-1] if x < 1 else num(x + 1e-6)


def sale(scenari):
    """Le barre servono solo se il ribasso cresce davvero con le offerte: altrimenti direbbero una cosa non vera."""
    m = [x["med"] for x in scenari or []]
    return len(m) >= 3 and all(b >= a * .97 for a, b in zip(m, m[1:])) and m[-1] >= m[0] * 1.3


def barre(scenari):
    mx = max(x["med"] for x in scenari) or 1
    r = "".join(f'<div class="rb-b"><span>{e(x["quando"])}</span><i style="width:{max(3, x["med"] / mx * 100):.0f}%"></i><b>{pc(x["med"])}</b></div>' for x in scenari)
    return (f'<h3 class="rb-h">Se offrono in tanti, il ribasso sale</h3>{r}'
            '<p style="font-size:12.5px;color:#86868b;margin-top:12px">Ribasso di chi ha vinto, per numero di offerte. Quante saranno, prima della gara non si sa.</p>')


def righe_gare(gare, aiuti, mostra_ente=True):
    """Elenco: ribasso in colonna a sinistra. 4 gare in vista, le altre con un tocco."""
    enti = [aiuti["ente"](x.get("ente") or "") for x in gare]
    molte = sum(1 for x in gare if x.get("stesso_ente")) * 2 >= len(gare)     # se sono quasi tutte di questo ente, si scrive solo negli altri
    def riga(x, ente):
        d = x.get("d") or ""
        mese = f"{MESI[int(d[5:7]) - 1]} {d[:4]}" if re.match(r"\d{4}-\d\d", d) else d
        v, o = vincitore(x.get("v"), aiuti["pubblico"]), x.get("o")
        dati = " · ".join(y for y in (e(mese), e(aiuti["euro"](x["i"])) if x.get("i") else "", f"{o} offert{'a' if o == 1 else 'e'}" if o else "") if y).replace(" ", "\u00a0").replace("\u00a0·\u00a0", "\u00a0· ")
        chi = "" if not mostra_ente or not ente or (molte and x.get("stesso_ente")) else f"<span>{e(ente)}</span>"
        return (f'<div class="rb-r"><div class="rb-p">{pc(x["r"])}</div><div class="rb-x"><strong>{e(titolo_breve(x.get("g"), aiuti["pulito"]))}</strong>'
                f'{chi}<span>{dati}</span>' + (f'<span class="v">Vinta da {e(v)}</span>' if v else "") + "</div></div>")
    R = [riga(x, t) for x, t in zip(gare, enti)]
    if len(R) <= 5:
        return "".join(R)
    return "".join(R[:4]) + f'<details class="rb-m"><summary>Vedi le altre {len(R) - 4} ›</summary>{"".join(R[4:])}</details>'


# ------------------------------------------------------------------ pezzi di testo
def soglia(st, rq):
    """('si'|'no'|None, metodo) dai documenti: prima la lettura dedicata, poi quella dei requisiti."""
    s = (st or {}).get("soglia") or {}
    if s.get("esclusione_automatica") in ("si", "no"):
        return s["esclusione_automatica"], s.get("metodo")
    x = (rq or {}).get("esclusione") or {}
    return ("si", x.get("metodo")) if x.get("si") else (None, None)


def da_sapere(resta, ea, crit, contesa, aiuti, met=None):
    p = []
    if crit == "oepv":
        p.append("<b>Offerta più vantaggiosa</b>: il prezzo è solo una parte del punteggio, conta anche l'offerta tecnica.")
    if ea == "si":
        p.append("<b>Esclusione automatica</b>: se arrivano almeno 5 offerte, chi ribassa oltre la soglia di anomalia è escluso. La soglia dipende dai ribassi di tutti." + (f" Qui si calcola con il metodo {met}." if met in ("A", "B", "C") else " Qui il metodo di calcolo si sorteggia." if met == "sorteggio" else ""))
    elif ea == "no" and crit != "oepv":
        p.append("<b>Niente esclusione automatica</b>: le offerte troppo basse vengono verificate una per una.")
    if resta.get("q_fissa"):
        eu = aiuti["euro"](resta["euro_mano"]) + " " if resta.get("euro_mano") else ""
        t = f"<b>Manodopera {eu}({num(resta['q_fissa'])}% dei lavori)</b>: per il codice resta fuori dall'importo ribassabile (art. 41, comma 14)"
        p.append(t + (', ma qui i documenti non dicono tutti la stessa cosa. <a href="#chiarire">Vedi «Da chiarire»</a>' if contesa else
                      ", salvo dimostrare un'organizzazione più efficiente."))
    if resta.get("diff") is not None and resta.get("verificato"):
        d = resta["diff"]
        cop = f" (sul {num(round(resta['coperto']))}% dell'importo)" if resta.get("coperto") else ""
        if abs(d) < 1:
            p.append(f"<b>Prezzi del progetto in linea con il prezzario</b>: confronto con il prezzario in vigore{cop}.")
        elif d < 0:
            p.append(f"<b>Prezzi del progetto {num(abs(d))}% sotto il prezzario</b>: confronto con il prezzario in vigore{cop}. A parità di ribasso ti resta meno margine.")
        else:
            p.append(f"<b>Prezzi del progetto {num(d)}% sopra il prezzario</b>: confronto con il prezzario in vigore{cop}. A parità di ribasso ti resta più margine.")
    return p


def fatti(p, chi):
    """Righe da toccare: si legge il fatto, la spiegazione si apre."""
    r = ""
    for t in p + ([chi] if chi else []):
        m = re.match(r"<b>(.*?)</b>\s*:?\s*(.*)$", t, re.S)
        testo = m.group(2)
        testo = testo[:1].upper() + testo[1:]
        r += f'<details class="rb-q"><summary>{m.group(1)}</summary><p>{testo}</p></details>'
    return f'<h3 class="rb-h">Da sapere prima di offrire</h3>{r}' if r else ""


def chi_vince(co, aiuti):
    if not co:
        return ""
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
    return f"<b>{e(tit)}</b>: {t}"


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
    con_barre = proc == "negoziata" and sale(gm.get("scenari"))
    cl, et = vicinanza(gm["p25"], gm["p75"])
    off = f" Di solito <b>{st['off']} offert{'a' if st['off'] == 1 else 'e'}</b>." if st.get("off") else ""
    if cl == "d":                              # sparsi: il numero singolo ingannerebbe, si mostra la forchetta
        forch = f"{uno(gm['min'])} – {uno(gm['max'])}"
        big = f'<div class="rb-big due{" lungo" if len(forch) > 10 else ""}">{forch}<small>%</small></div>'
        frase = f"{'In media' if media else 'Valore centrale'} <b>{pc(gm['med'])}</b>, ma da solo dice poco: guarda le singole gare.{off}"
    else:
        big = f'<div class="rb-big">{pc(gm["med"])[:-1]}<small>%</small></div>'
        frase = f"Dal <b>{uno(gm['min'])}%</b> al <b>{uno(gm['max'])}%</b>.{off}"
    if stesso * 2 >= n:
        frase += " Sono tutte di questo ente." if stesso == n else f" {stesso} su {n} sono di questo ente."
    err, em = gm.get("errore_storico"), gm.get("errore_mediano")
    if err and crit:
        aff = (f"Prova sulle gare del 2025, usando per ognuna solo quelle aggiudicate prima: il ribasso vero si è scostato da questo valore di {num(err)} punti in media"
               + (f", metà delle volte meno di {num(em)}" if em else "") + ".")
    else:
        aff = "Il criterio di aggiudicazione non risulta dai documenti, quindi il confronto mescola gare al prezzo più basso e a offerta più vantaggiosa."
    come = (f"Prendiamo le gare di lavori già aggiudicate dal 2023, con la stessa procedura{' e lo stesso criterio' if crit else ''}, e le ordiniamo per somiglianza: "
            f"categoria SOA, distanza, stesso ente, importo, tipo di lavoro. "
            + (f"In alto c'è la forchetta delle prime {n}, dal ribasso più basso al più alto: quando sono così diversi un numero solo ingannerebbe." if cl == "d" else
               f"Il numero in alto è la media delle prime {n}, quelle elencate qui." if media else
               f"Il numero in alto è il valore centrale delle prime {n}, quelle elencate qui: metà sta sopra, metà sotto.")
            + (" Le barre per numero di offerte usano fino a 200 gare simili." if con_barre else ""))
    poco = " In questo tipo di gara il dato è poco preciso." if not (err and crit) or err > 5 else ""
    return (f'<div class="card" id="ribasso"><h2 class="rb-k">Ribasso nelle {n} gare più simili</h2>{big}<span class="rb-et {cl}">{et}</span>'
            f'{barra([x["r"] for x in G])}<p class="rb-s">{frase}</p>{barre(gm["scenari"]) if con_barre else ""}'
            f'<h3 class="rb-h">Le gare</h3>{righe_gare(G, aiuti)}'
            f'{fatti(da_sapere(resta, ea, crit, contesa, aiuti, met), chi_vince(co, aiuti))}'
            f'<div class="rb-f">Dati ANAC del passato, non una previsione.{poco}'
            f'<details class="rb-c"><summary>Come lo calcoliamo ›</summary><p>{sub}</p><p>{come}</p><p>{aff}</p></details>'
            f'<p>Fonte: Banca dati nazionale dei contratti pubblici, ANAC (CC BY-SA 4.0).</p></div></div>')


def sezione_fasce(st, co, rq, resta, contesa, aiuti, ente, anni):
    """Riserva quando le gare gemelle non bastano: numeri per ente/provincia/regione e fascia d'importo."""
    ea, met = soglia(st, rq)
    ult = st.get("ultime") or (st.get("ente_poche") or {}).get("ultime") or []
    cl, et = vicinanza(st["p25"], st["p75"])
    off = f" In media <b>{round(st['off'])} offerte</b>." if st.get("off") else ""
    if cl == "d":
        forch = f"{uno(st['p25'])} – {uno(st['p75'])}"
        big = f'<div class="rb-big due{" lungo" if len(forch) > 10 else ""}">{forch}<small>%</small></div>'
        frase = f"Metà delle {st['n']} gare è in questa forchetta. Al centro <b>{pc(st['med'])}</b>.{off}"
    else:
        big = f'<div class="rb-big">{pc(st["med"])[:-1]}<small>%</small></div>'
        frase = f"Metà delle {st['n']} gare è tra <b>{uno(st['p25'])}%</b> e <b>{uno(st['p75'])}%</b>.{off}"
    return (f'<div class="card" id="ribasso"><h2 class="rb-k">Ribasso nelle gare simili</h2>{big}<span class="rb-et {cl}">{et}</span>'
            f'<p class="rb-s">{frase}</p><p class="rb-s">Confronto: {e(st.get("descr", ""))} ({e(anni)}).</p>'
            + (f'<h3 class="rb-h">Le ultime gare {e(st["cat"])} di {e(ente)}</h3>{righe_gare(ult, aiuti, False)}' if ult else "")
            + f'{fatti(da_sapere(resta, ea, None, contesa, aiuti, met), chi_vince(co, aiuti))}'
            f'<div class="rb-f">Dati ANAC del passato, non una previsione.<p>Fonte: Banca dati nazionale dei contratti pubblici, ANAC (CC BY-SA 4.0).</p></div></div>')


# ------------------------------------------------------------------ riquadro nell'email (stesso disegno, solo tabelle: Gmail e Outlook non leggono il resto)
def _barra_email(valori):
    """Come nella scheda: scala uguale per tutte, fascia chiara dal ribasso più basso al più alto, più scuro dove cadono le gare."""
    fine = 40 if max(valori) <= 40 else 60 if max(valori) <= 60 else 100
    passi = 40
    b = lambda v: min(passi - 1, int(v / fine * passi))
    pieni, lo, hi = {b(v) for v in valori}, b(min(valori)), b(max(valori))
    col = ["#5aa9ff" if i in pieni else "#cfe4ff" if lo <= i <= hi else "#ececf0" for i in range(passi)]
    celle, i = "", 0
    while i < passi:                             # celle vicine dello stesso colore unite: email più leggera
        j = i
        while j < passi and col[j] == col[i]:
            j += 1
        celle += f'<td width="{(j - i) * 100 / passi:g}%" height="10" bgcolor="{col[i]}" style="height:10px;line-height:10px;font-size:1px;background:{col[i]}">&nbsp;</td>'
        i = j
    sc = 'style="font-size:11px;color:#86868b;padding-top:4px"'
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:14px;table-layout:fixed;border-radius:6px;overflow:hidden"><tr>{celle}</tr></table>'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td {sc}>0%</td><td align="center" {sc}>{fine // 2}%</td><td align="right" {sc}>{fine}%</td></tr></table>')


def riga(st):
    """Il ribasso delle gare simili in una riga, per l'email corta: stessi numeri del riquadro della scheda."""
    if not st:
        return ""
    gm = st.get("gemelle")
    if gm:
        return f"Ribasso nelle {len(gm['simili'])} gare più simili: dal {uno(gm['min'])}% al {uno(gm['max'])}%"
    return f"Ribasso nelle gare simili: metà tra {uno(st['p25'])}% e {uno(st['p75'])}%"


def email(st, rq, resta, crit, contesa, aiuti, url):
    """Riquadro ribasso dell'email: numero (o forchetta), etichetta, barra, tre gare vere, i fatti da sapere. Stessi numeri della scheda."""
    if not st:
        return ""
    gm = st.get("gemelle")
    ea, _ = soglia(st, rq)
    cl, et = vicinanza(*((gm["p25"], gm["p75"]) if gm else (st["p25"], st["p75"])))
    off = f" Di solito {st['off']} offert{'a' if st['off'] == 1 else 'e'}." if gm and st.get("off") else f" In media {round(st['off'])} offerte." if st.get("off") else ""
    if gm:
        G = gm["simili"]
        tit, lo, hi, med = f"Ribasso nelle {len(G)} gare più simili", gm["min"], gm["max"], gm["med"]
        frase = (f"{'In media' if gm.get('stat') == 'media' else 'Valore centrale'} <b>{pc(med)}</b>, ma da solo dice poco: guarda le singole gare.{off}" if cl == "d" else
                 f"Dal <b>{uno(lo)}%</b> al <b>{uno(hi)}%</b>.{off}")
        valori = [x["r"] for x in G]
    else:
        G = (st.get("ultime") or (st.get("ente_poche") or {}).get("ultime") or [])
        tit, lo, hi, med = "Ribasso nelle gare simili", st["p25"], st["p75"], st["med"]
        frase = (f"Metà delle {st['n']} gare è in questa forchetta. Al centro <b>{pc(med)}</b>.{off}" if cl == "d" else
                 f"Metà delle {st['n']} gare è tra <b>{uno(lo)}%</b> e <b>{uno(hi)}%</b>.{off}")
        valori = []
    big = f"{uno(lo)} – {uno(hi)}" if cl == "d" else pc(med)[:-1]
    bg, fg = {"v": ("#e8f7ee", "#1a7f45"), "g": ("#fff6e0", "#8a6100"), "d": ("#fff0e6", "#b4490b")}[cl]
    righe = ""
    for x in G[:3]:
        d, v = x.get("d") or "", vincitore(x.get("v"), aiuti["pubblico"])
        altri = " e altri" if re.search(r" con (?:un'altra impresa|altre \d+ imprese)$", v) else ""
        v = re.sub(r" con (?:un'altra impresa|altre \d+ imprese)$", "", v)
        m_, mx = re.match(r"(.{4,}?(?:S\.r\.l\.s?\.?|S\.p\.A\.|S\.n\.c\.|S\.a\.s\.))\s*[-–,].*$", v), 26 if altri else 34
        v = m_.group(1) if m_ else v
        v = (v if len(v) <= mx else re.sub(r"\s+(?:di|e|del|della|-)?$", "", v[:mx - 1].rsplit(" ", 1)[0]) + "…") + altri
        righe += (f'<tr style="font-size:13px;line-height:1.4"><td width="58" style="padding:4px 8px 4px 0;font-weight:700;color:#1d1d1f;white-space:nowrap">{pc(x["r"])}</td>'
                  f'<td style="padding:4px 0;color:#3a3a3c">{e(v or "vincitore non indicato")}</td>'
                  f'<td align="right" style="padding:4px 0 4px 8px;color:#86868b;white-space:nowrap">{d[:4]}</td></tr>')
    breve = {"Offerta più vantaggiosa": "Offerta più vantaggiosa: conta anche l'offerta tecnica",
             "Esclusione automatica": "Esclusione automatica: con almeno 5 offerte, chi ribassa troppo è escluso",
             "Niente esclusione automatica": "Niente esclusione automatica: le offerte troppo basse vengono verificate"}
    sapere = [re.match(r"<b>(.*?)</b>", t, re.S).group(1) for t in da_sapere(resta or {}, ea, crit, contesa, aiuti)]
    sapere = [breve.get(t, t + ", di norma fuori dal ribasso" if t.startswith("Manodopera") and not contesa else t) for t in sapere]
    fatti_ = ("".join(f'<div style="font-size:13px;line-height:1.45;color:#1d1d1f;margin-top:5px">• {t}</div>' for t in sapere))
    link = f"Vedi tutte le {len(G)} gare ›" if gm and len(G) > 3 else "Vedi i dettagli nella scheda ›"
    return (f'<div style="margin-top:16px;background:#fbfbfd;border:1px solid #ececf0;border-radius:16px;padding:16px">'
            f'<div style="font-size:13px;font-weight:600;color:#6e6e73">{tit}</div>'
            f'<div style="font-size:{34 if cl == "d" else 40}px;font-weight:700;letter-spacing:-.04em;line-height:1.1;color:#1d1d1f;margin:4px 0 8px;white-space:nowrap">{big}<span style="font-size:20px;font-weight:600;color:#86868b;letter-spacing:0">%</span></div>'
            f'<span style="display:inline-block;font-size:12px;font-weight:600;border-radius:99px;padding:5px 11px;background:{bg};color:{fg}">{et}</span>'
            f'{_barra_email(valori) if valori else ""}'
            f'<div style="font-size:13px;line-height:1.45;color:#3a3a3c;margin:10px 0">{frase}</div>'
            + (f'<div style="border-top:1px solid #ececf0;padding-top:8px;font-size:12px;color:#86868b">{"Le 3 più simili" if gm and len(G) >= 3 else "Le ultime"} · chi ha vinto</div>'
               f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{righe}</table>' if righe else "")
            + f'<div style="padding-top:8px"><a href="{e(url)}#ribasso" style="font-size:13px;font-weight:600;color:#007aff;text-decoration:none">{link}</a></div>'
            + (f'<div style="font-size:13px;font-weight:700;color:#1d1d1f;margin-top:14px">Da sapere prima di offrire</div>{fatti_}' if fatti_ else "")
            + '<div style="font-size:11px;color:#86868b;margin-top:12px">Dati ANAC del passato, non una previsione.</div></div>')
