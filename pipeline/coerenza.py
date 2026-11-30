"""Controllo di coerenza tra computo metrico e progetto (fase 1, senza intelligenza artificiale).

Confronta solo numeri scritti esplicitamente nei documenti di gara, e segnala solo differenze nette.
Ogni segnalazione è "da chiarire", mai "errore": viene con il riferimento preciso e una domanda di chiarimento pronta.

Controlli:
  1. totale del computo metrico  <->  importo dei lavori del bando
  2. totale lavori del quadro economico  <->  importo dei lavori del bando
  3. costi della sicurezza e della manodopera: quadro economico  <->  bando/disciplinare
  4. prezzi del computo  <->  elenco prezzi unitari (stesso codice, prezzo diverso; voci del computo assenti dall'elenco)
  5. lavorazioni di categorie specialistiche nel computo (oltre il 10%)  <->  categorie dichiarate nel bando
  6. quantità delle voci principali: computo  <->  relazione tecnica (calcolate in garapronta.controllo_quantita)
  7. prezzario usato dal progetto  <->  prezzario in vigore (informativo)
"""
import re

NUMX = r"\d{1,3}(?:[ .´'’]\d{3})+,\d{2}|\d+,\d{2}"


def _n(s):
    try:
        return float(re.sub(r"[ .´'’]", "", s).replace(",", "."))
    except ValueError:
        return None


def euro(x):
    s = f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s + " €"


# ---------------- numeri scritti in lettere ("quattrocentoottanta/30") ----------------
_PAROLE = [("milioni", "M"), ("milione", "M"), ("mila", "K"), ("mille", "k"), ("cento", "C"),
           ("novanta", 90), ("novant", 90), ("ottanta", 80), ("ottant", 80), ("settanta", 70), ("settant", 70),
           ("sessanta", 60), ("sessant", 60), ("cinquanta", 50), ("cinquant", 50), ("quaranta", 40), ("quarant", 40),
           ("trenta", 30), ("trent", 30), ("venti", 20), ("vent", 20), ("diciannove", 19), ("diciotto", 18),
           ("diciassette", 17), ("sedici", 16), ("quindici", 15), ("quattordici", 14), ("tredici", 13), ("dodici", 12),
           ("undici", 11), ("dieci", 10), ("nove", 9), ("otto", 8), ("sette", 7), ("sei", 6), ("cinque", 5),
           ("quattro", 4), ("tré", 3), ("tre", 3), ("due", 2), ("uno", 1), ("una", 1), ("un", 1), ("zero", 0)]


def lettere(s):
    """'centonovantadue/69' -> 192.69 ; None se non è un numero in lettere pulito."""
    s = re.sub(r"\s+", "", (s or "").lower()).replace("é", "e").replace("è", "e")
    m = re.fullmatch(r"([a-z]+)/(\d{1,2})", s)
    if not m:
        return None
    w, i, tot, cur = m.group(1), 0, 0, 0
    while i < len(w):
        for p, v in _PAROLE:
            if w.startswith(p, i):
                if v == "C":
                    cur = (cur or 1) * 100
                elif v == "k":
                    tot += 1000
                elif v == "K":
                    tot += (cur or 1) * 1000; cur = 0
                elif v == "M":
                    tot += (cur or 1) * 1_000_000; cur = 0
                else:
                    cur += v
                i += len(p)
                break
        else:
            if w[i] == "e":          # "milleecento"
                i += 1
                continue
            return None
    return tot + cur + int(m.group(2).ljust(2, "0")) / 100


# ---------------- documenti ----------------
def migliori(testi):
    """Un testo per documento (il più lungo tra copie .pdf / .p7m / ritagliate)."""
    out = {}
    for nome, tipo, t in testi:
        base = re.sub(r"\.p7m$", "", nome, flags=re.I).lower()
        if t and len(t) > len(out.get(base, ("", "", ""))[2]):
            out[base] = (nome, tipo, t)
    return list(out.values())


def _riga(t, chiave, escludi=None):
    """Primo importo sulla riga che contiene la chiave (o sulla riga dopo)."""
    righe = t.splitlines()
    for i, r in enumerate(righe):
        if re.search(chiave, r, re.I) and not (escludi and re.search(escludi, r, re.I)):
            for x in (r, righe[i + 1] if i + 1 < len(righe) else ""):
                nn = [_n(m) for m in re.findall(NUMX, x)]
                nn = [v for v in nn if v and v > 50]
                if nn:
                    return nn[-1], r.strip()[:140]
    return None, None


def totale_computo(t):
    m = list(re.finditer(r"TOTALE\s+(?:euro|€)\s*(" + NUMX + ")", t, re.I))
    if m:
        return _n(m[-1].group(1))
    v, _ = _riga(t, r"^\s*(?:IMPORTO\s+)?TOTALE\s+(?:COMPLESSIVO\s+)?(?:DEI\s+)?LAVORI\b")
    return v


def quadro_economico(docs):
    for nome, tipo, t in docs:
        if re.search(r"quadro\s*economico|\bQ\.?E\.?\b", nome, re.I) and len(t) > 200:
            tot, _ = _riga(t, r"(?:IMPORTO\s+)?(?:TOTALE|COMPLESSIVO)\s+(?:DEI\s+|DEGLI\s+)?LAVORI|TOTALE\s+(?:DEI\s+)?LAVORI\s+A\s+BASE",
                           escludi=r"netto|al\s+netto|soggett[oi]\s+a\s+ribasso|somme")
            sic, _ = _riga(t, r"(?:oneri|costi)\b.{0,40}sicurezza", escludi=r"spese\s+tecniche|coordinament")
            mo, _ = _riga(t, r"manodopera|costo\s+del\s+personale")
            return {"nome": nome, "totale": tot, "sicurezza": sic, "manodopera": mo}
    return None


def elenco_prezzi(docs):
    """Codice -> prezzo dall'elenco prezzi unitari (prezzo in lettere, che è quello contrattuale)."""
    out = {}
    for nome, tipo, t in docs:
        if not (tipo == "elenco_prezzi" or re.search(r"elenco\s*(?:dei\s*)?prezzi", nome, re.I)):
            continue
        for blocco in re.split(r"(?m)^\s*Nr\.\s*\d+\s", t)[1:]:
            cod = ""
            for r in blocco.splitlines():
                if r[:1].strip() and not re.match(r"(COMMITTENTE|Num|TARIFFA|D E S|unit|misura|PRE|LAVORI|VOCI|Pag)", r, re.I):
                    tok = r.split()[0]
                    if re.fullmatch(r"[A-Za-z0-9_.\-/]+", tok) and (any(c.isdigit() for c in tok) or "NP" in tok.upper()):
                        cod += tok
            m = re.search(r"euro\s*\(([^)]+)\)", blocco)
            p = lettere(m.group(1)) if m else None
            if cod and p:
                out.setdefault(re.sub(r"\s", "", cod.upper()), p)
    return out


# lavorazioni che appartengono a categorie specialistiche, riconosciute da parole inequivocabili
SPECIALI = {
    "OS 30": ("impianti elettrici", r"\bcav[oi]\s+(?:unipolar|multipolar|elettric|FG|N07)|quadr[oi]\s+elettric|interruttor[ei]\s+(?:magnetoterm|differenz)|impianto\s+elettrico|plafonier|prese?\s+(?:di\s+corrente|elettric)"),
    "OS 28": ("impianti termici e di condizionamento", r"\bcaldai|radiator|pompa\s+di\s+calore|ventilconvettor|fan.?coil|impianto\s+(?:termico|di\s+climatizzazione|di\s+riscaldamento)|split\s+(?:a\s+parete|inverter)"),
    "OS 3": ("impianti idrico-sanitari", r"\bvaso\s+(?:igienico|wc)|\blavabo|piatto\s+doccia|miscelator|rubinett"),
    "OS 4": ("ascensori", r"\bascensor|montacarich|piattaforma\s+elevatrice|servoscala"),
    "OS 10": ("segnaletica stradale", r"segnaletica\s+(?:orizzontale|verticale)|cartell[oi]\s+stradal|strisce\s+(?:di\s+mezzeria|pedonal)"),
    "OS 12-A": ("barriere stradali di sicurezza", r"barriera\s+(?:stradale\s+)?di\s+sicurezza|guard.?rail|new\s*jersey|barriera\s+bordo\s+(?:ponte|rilevato)"),
    "OS 12-B": ("barriere paramassi", r"barrier[ae]\s+paramassi|rete\s+paramassi|fermaneve|rilevato\s+paramassi"),
    "OS 24": ("verde e arredo urbano", r"messa\s+a\s+dimora|tappeto\s+erboso|semina\s+di\s+prato|fornitura\s+di\s+(?:alber|arbust|piant)"),
    "OG 10": ("pubblica illuminazione", r"pubblica\s+illuminazione|palo\s+(?:di|per)\s+illuminazione|armatura\s+stradale|apparecchio\s+(?:di\s+)?illuminazione\s+stradale"),
}
COMPRESE = {"OG 11": {"OS 30", "OS 28", "OS 3"}, "OG 1": {"OS 4"}, "OG 3": {"OS 10"}, "OG 10": {"OS 30"}}  # dove le parole chiave si sovrappongono


def _cat(c):
    c = re.sub(r"\s+", "", (c or "").upper())
    m = re.match(r"(O[GS])(\d+)(-?[AB])?", c)
    return f"{m.group(1)} {m.group(2)}{('-' + m.group(3).strip('-')) if m.group(3) else ''}" if m else c


def controlla(it, rq, ac, voci_computo, testi):
    """Restituisce {"ok": [...], "chiarire": [{"titolo", "dettaglio", "domanda"}], "info": [...]} o None se non c'è computo."""
    if not voci_computo:
        return None
    docs = migliori(testi)
    ok, chi, info = [], [], []
    valore = it.get("valore") or 0
    sic_b = (ac.get("sicurezza") or {}).get("importo")
    mo = ac.get("manodopera") or {}
    mo_b = mo.get("importo") if re.search(r"disciplinare|bando|lettera|avviso", mo.get("fonte") or "", re.I) else None

    def diversi(a, b):
        return abs(a - b) >= 100 and abs(a - b) >= 0.001 * max(a, b)

    # 1-3. totali: diciamo "coincide" quando coincide; segnaliamo una differenza solo se computo e quadro economico
    #      concordano tra loro e insieme differiscono dal bando (due documenti contro uno: non è un nostro errore di lettura)
    SIC = r"sicurezza|oneri|PSC|\bS\.?\d|manodopera"
    principali = [(n, ti, t) for n, ti, t in docs if (ti == "computo" or re.search(r"comput", n, re.I)) and not re.search(SIC, n.split("/")[-1], re.I)]
    totali = [(n.split("/")[-1], totale_computo(t)) for n, ti, t in principali]
    totali = [(n, v) for n, v in totali if v]
    qe = quadro_economico(docs)
    uguale = netto = spiegato = a_lotti = None
    if valore and totali:
        candidati = [v for _, v in totali] + ([sum(v for _, v in totali)] if len(totali) > 1 else [])
        uguale = next((v for v in candidati if not diversi(v, valore)), None)
        netto = next((v for v in candidati if sic_b and not diversi(v, valore - sic_b)), None)
        if uguale or netto:
            ok.append(f"Il totale del computo metrico ({euro(uguale or netto)}) coincide con l'importo dei lavori del bando"
                      + (" al netto dei costi della sicurezza" if not uguale else "") + ".")
        else:
            gap = abs(valore - totali[0][1]) if len(totali) == 1 else None
            testo_qe_bando = " ".join(t for n, ti, t in docs if ti in ("disciplinare", "bando", "lettera_invito") or re.search(r"quadro\s*economico", n, re.I))
            spiegato = gap and any(abs(_n(x) - gap) <= 1 for x in re.findall(NUMX, testo_qe_bando) if _n(x))
            a_lotti = len(re.findall(r"\blott[oi]\s*(?:n\.?\s*)?\d", testo_qe_bando, re.I)) >= 2
            if spiegato:
                ok.append(f"Il totale del computo metrico ({euro(totali[0][1])}) più gli importi a parte indicati nel bando o nel quadro economico "
                          f"({euro(gap)}) fa l'importo del bando.")
        if not (uguale or netto) and not spiegato and not a_lotti and len(totali) == 1 and qe and qe["totale"] and not diversi(qe["totale"], totali[0][1]):
            tc = totali[0][1]
            if abs(tc - valore) >= 5000 or abs(tc - valore) >= 0.02 * valore:
                chi.append({"titolo": "Computo e quadro economico diversi dall'importo del bando",
                            "dettaglio": f"Computo metrico ({totali[0][0]}) e quadro economico: {euro(tc)}. Bando: {euro(valore)}"
                                         + (f" (di cui sicurezza {euro(sic_b)})" if sic_b else "") + f". Differenza {euro(abs(tc - valore))}.",
                            "domanda": f"Il totale del computo metrico estimativo e del quadro economico ({euro(tc)}) non coincide con l'importo dei lavori "
                                       f"posto a base di gara ({euro(valore)}). Si chiede di confermare l'importo corretto."})
    if qe and qe["totale"] and valore and not diversi(qe["totale"], valore):
        ok.append(f"Il quadro economico riporta lo stesso importo dei lavori del bando ({euro(valore)}).")
    if qe and qe["sicurezza"] and sic_b and not diversi(qe["sicurezza"], sic_b):
        ok.append(f"I costi della sicurezza ({euro(sic_b)}) coincidono tra bando/disciplinare e quadro economico.")
    if qe and qe["manodopera"] and mo_b and not diversi(qe["manodopera"], mo_b):
        ok.append(f"I costi della manodopera ({euro(mo_b)}) coincidono tra bando/disciplinare e quadro economico.")

    letto = sum(v["imp"] for v in voci_computo)
    rif = sum(v for _, v in totali) if totali else 0
    voci_affidabili = not rif or letto >= 0.75 * min(rif, max(v for _, v in totali))   # abbiamo letto quasi tutte le voci

    # 4. elenco prezzi
    ep = elenco_prezzi(docs)
    k = lambda c: re.sub(r"[^A-Z0-9]", "", (c or "").upper())
    ep = {k(c): p for c, p in ep.items()}
    cod_c = {k(v.get("cod")) for v in voci_computo if v.get("cod")}
    from collections import defaultdict
    prezzi_c = defaultdict(set)
    for v in voci_computo:
        if v.get("cod") and v.get("prezzo"):
            prezzi_c[k(v["cod"])].add(round(v["prezzo"], 2))
    ambigui = {c for c, ps in prezzi_c.items() if len(ps) > 1} | {c for c in cod_c if len(c) < 5 or re.fullmatch(r"NP\d{0,2}|AP\d{0,2}", c)}
    trovati = cod_c & set(ep)
    if voci_affidabili and ep and cod_c and len(trovati) >= 0.7 * len(cod_c):
        tot = sum(v["imp"] for v in voci_computo) or 1
        diff, mancano = [], []
        for v in voci_computo:
            c = k(v.get("cod"))
            if not c:
                continue
            if c in ep:
                p = v.get("prezzo")
                coerente = p and v.get("qta") and abs(v["qta"] * p - v["imp"]) <= 0.01 * v["imp"] + 1   # prezzo letto bene dal computo
                effetto = abs(p - ep[c]) * v["qta"] if p else 0
                if coerente and c not in ambigui and abs(p - ep[c]) > max(0.01, 0.005 * ep[c]) and effetto >= max(300, 0.002 * tot) \
                        and 0.33 <= p / ep[c] <= 3 and effetto <= 0.2 * tot:   # oltre: è quasi sempre una lettura sbagliata
                    diff.append((v, ep[c]))
            elif c not in ambigui and len(trovati) >= 0.95 * len(cod_c) and v["imp"] >= 0.02 * tot and not re.search(r"stima\s+analitica|sicurezza", v.get("descr") or "", re.I):
                mancano.append(v)
        for v, p in diff[:5]:
            chi.append({"titolo": "Prezzo diverso tra computo ed elenco prezzi",
                        "dettaglio": f"Voce {v['cod']} ({(v.get('descr') or '')[:90]}): computo {euro(v['prezzo'])}/{v.get('um') or 'u'}, "
                                     f"elenco prezzi {euro(p)}/{v.get('um') or 'u'}. Effetto sull'importo: {euro(abs(v['prezzo'] - p) * v['qta'])}.",
                        "domanda": f"Per la voce {v['cod']} il computo metrico applica il prezzo di {euro(v['prezzo'])} mentre l'elenco prezzi unitari "
                                   f"riporta {euro(p)}. Si chiede quale prezzo sia da considerare contrattualmente valido."})
        for v in mancano[:3]:
            chi.append({"titolo": "Voce del computo assente dall'elenco prezzi",
                        "dettaglio": f"Voce {v['cod']} ({(v.get('descr') or '')[:90]}), {euro(v['imp'])} nel computo.",
                        "domanda": f"La voce {v['cod']} del computo metrico ({euro(v['imp'])}) non compare nell'elenco prezzi unitari. "
                                   f"Si chiede di integrare l'elenco prezzi o di indicare il prezzo applicabile."})
        if not diff and not mancano:
            ok.append(f"Le {len(trovati)} voci del computo hanno lo stesso prezzo dell'elenco prezzi unitari.")

    # 5. categorie specialistiche non dichiarate
    dichiarate = {_cat(c.get("cat")) for c in (rq or {}).get("categorie") or []} or {_cat(c) for c in it.get("cat") or []}
    comprese = set().union(*[COMPRESE.get(c, set()) for c in dichiarate]) if dichiarate else set()
    base = max(sum(v["imp"] for v in voci_computo if not re.search(r"stima\s+analitica|costi\s+della\s+sicurezza", v.get("descr") or "", re.I)),
               (rif - (sic_b or 0)) if rif and rif <= 1.05 * (valore or rif) else 0) or 1
    trovate = False
    for cat, (nome, rx) in SPECIALI.items():
        imp = sum(v["imp"] for v in voci_computo if re.search(rx, v.get("descr") or "", re.I))
        quota = imp / base
        if voci_affidabili and valore >= 150000 and quota >= 0.10 and imp >= 5000 and dichiarate and cat not in dichiarate and cat not in comprese:
            trovate = True
            chi.append({"titolo": f"Lavorazioni {cat} ({nome}) non indicate tra le categorie",
                        "dettaglio": f"Nel computo ci sono {nome} per circa {euro(imp)} ({round(quota * 100)}% dei lavori). "
                                     f"Categorie del bando: {', '.join(sorted(dichiarate))}. Sopra il 10% una lavorazione di categoria diversa "
                                     f"di norma va indicata come scorporabile, con i requisiti relativi.",
                        "domanda": f"Il computo metrico comprende lavorazioni riconducibili alla categoria {cat} ({nome}) per circa {euro(imp)}, "
                                   f"pari al {round(quota * 100)}% dell'importo dei lavori, non indicate tra le categorie del bando. Si chiede di "
                                   f"confermare se tali lavorazioni rientrino nella categoria prevalente o costituiscano categoria scorporabile, "
                                   f"e con quali requisiti di qualificazione."})
    if dichiarate and not trovate and voci_affidabili and valore >= 150000:
        ok.append("Nel computo non ci sono lavorazioni specialistiche oltre il 10% fuori dalle categorie del bando ("
                  + ", ".join(sorted(dichiarate)) + ").")

    # 7. prezzario
    pz = (ac.get("prezzari") or [None])[0]
    agg = ac.get("aggiornato") or {}
    if pz and pz.get("anno"):
        frase = f"Prezzi dal prezzario {pz['regione']} {pz['anno']} ({pz['quota']}% delle voci)"
        if agg.get("diff") is not None and pz["anno"] < 2026:
            frase += f": con il prezzario in vigore il computo varrebbe {'+' if agg['diff'] > 0 else ''}{str(agg['diff']).replace('.', ',')}%"
        info.append(frase + ".")
    return {"ok": ok, "chiarire": chi, "info": info}


# ---------------- fase 2: lettura di relazione e capitolato (Claude) ----------------
# Claude scrive coerenza2/AAAA/MM/GG.json seguendo pipeline/COERENZA2.md. Qui si tiene SOLO ciò che si può verificare:
# ogni citazione deve comparire davvero nel documento indicato, e le "assenze" non devono comparire nel computo.
def _norm(t):
    t = (t or "").replace("’", "'").replace("´", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"-\s*\n\s*", "", t)            # parole spezzate a fine riga
    return re.sub(r"\s+", " ", t).strip().lower()


def verifica_fase2(r, testi):
    """r = {"ok": [{"testo", "citazioni"}], "chiarire": [{"titolo", "dettaglio", "domanda", "citazioni", "assente_nel_computo"}]}."""
    if not r:
        return None
    docs = [(n.split("/")[-1].lower(), ti, _norm(t)) for n, ti, t in migliori(testi)]
    tutto = " ".join(t for _, _, t in docs)
    computo = " ".join(t for n, ti, t in docs if ti == "computo" and not re.search(r"sicurezza", n))

    def citazione_vera(c):
        q = _norm(c.get("testo"))
        if len(q) < 12:
            return False
        d = (c.get("doc") or "").lower()
        dove = [t for n, ti, t in docs if d and (d in n or n in d)] or [tutto]
        return any(q in t for t in dove)

    def tiene(x):
        cit = x.get("citazioni") or []
        if not cit or not all(citazione_vera(c) for c in cit):
            return False
        return not any(re.search(p, computo, re.I) for p in x.get("assente_nel_computo") or [])

    out = {"ok": [x for x in r.get("ok") or [] if tiene(x)], "chiarire": [x for x in r.get("chiarire") or [] if tiene(x)]}
    out["scartati"] = len(r.get("ok") or []) + len(r.get("chiarire") or []) - len(out["ok"]) - len(out["chiarire"])
    return out
