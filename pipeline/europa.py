"""Gare uscite sulla Gazzetta europea (tools/ted.py) e non ancora presenti sul portale ANAC: di solito ANAC arriva 1-3 giorni dopo, qualcuna non arriva mai.
Nelle email diventano un blocco a parte ("Appena uscite in Gazzetta europea"): titolo, ente, importo, scadenza e link ufficiale, nient'altro.
La scheda completa arriva quando la gara compare su ANAC (serve il CIG).
  python pipeline/europa.py indice   -> indici/cpv_nomi.json (codice CPV -> nome italiano usato da ANAC, imparato dalle gare presenti in entrambi)"""
import collections, datetime as dt, html, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ted_abbina as T

NAT = {"works": "Lavori", "services": "Servizi", "supplies": "Forniture"}
NOMI = "indici/cpv_nomi.json"
_D = {}
FUORI = re.compile(r"European (?:Commission|Food|Training|Union|Parliament)|European University|El Salvador|concession\w* demanial", re.I)


def indice():
    A, C = T.Anac((dt.date.today() - dt.timedelta(200)).isoformat()), collections.defaultdict(collections.Counter)
    for v in T.carica_ted((dt.date.today() - dt.timedelta(150)).isoformat()).values():
        come, a, _ = A.cerca(v)
        c = T.uno(v[-1].get("main-classification-proc"))[:8]
        if come and c and len(a["items"]) == 1 and a["items"][0].get("cpv"):
            C[c][str(a["items"][0]["cpv"])] += 1
    vecchi = json.load(open(NOMI)) if os.path.exists(NOMI) else {}
    vecchi.update({c: x.most_common(1)[0][0] for c, x in C.items()})
    json.dump(dict(sorted(vecchi.items())), open(NOMI, "w"), ensure_ascii=False, indent=0)
    print("nomi CPV:", len(vecchi))


def _nome_cpv(c):
    N = _D.setdefault("cpv", json.load(open(NOMI)) if os.path.exists(NOMI) else {})
    if c in N:
        return N[c]
    for k in range(7, 3, -1):       # famiglia superiore: solo se il codice esiste davvero in elenco
        x = c[:k].ljust(8, "0")
        if x in N:
            return N[x]
    return ""


def come_anac(n):
    """Avviso TED nella forma dei nostri avvisi ANAC (un elemento per lotto), solo per usare gli stessi filtri: il CIG resta vuoto."""
    L = lambda k: T.lista(n.get(k))
    tit, m = html.unescape(html.unescape(T.uno(n.get("title-proc")))), max(1, len(T.lista(n.get("identifier-lot"))))
    pr = lambda k, i: (L(k)[i] if len(L(k)) == m else (L(k)[0] if len(L(k)) == 1 else None))
    items = []
    for i in range(m):
        nat = NAT.get(pr("contract-nature-main-lot", i) or n.get("contract-nature-main-proc"), "")
        items.append({"cig": None, "natura": nat, "descr": html.unescape(html.unescape(T.uno(pr("title-lot", i)) or tit))[:1200], "cat": [], "istat": pr("place-of-performance-city-lot", i),
                      "cpv": _nome_cpv(str(pr("main-classification-lot", i) or n.get("main-classification-proc") or "").strip("[]' ")[:8]),
                      "valore": T.num(pr("estimated-value-lot", i)) or None, "nuts": pr("place-of-performance-subdiv-lot", i) or "", "scadenza": None})
    scad = sorted(str(x)[:10] for x in L("deadline-receipt-tender-date-lot") + L("deadline-receipt-request-date-lot") if x)
    ore = [str(x)[:5] for x in L("deadline-receipt-tender-time-lot")]
    return {"id": "ted-" + n["publication-number"], "tipologia": "BANDI", "titolo": tit, "ente": T.uno(n.get("buyer-name")).split(" | ")[0], "items": items,
            "scadenza": scad[0] if scad else None, "ora": ore[0] if len(set(ore)) == 1 and len(set(scad)) == 1 else "", "valore": T.num(n.get("estimated-value-proc")) or None,
            "link": f"https://ted.europa.eu/it/notice/-/detail/{n['publication-number']}", "doc": next((x for x in L("document-url-lot") if str(x).startswith("http")), None)}


def nuove(giorno):
    """Gare la cui prima pubblicazione in Gazzetta è di quel giorno (gg/mm/aaaa) e che ANAC non ha ancora."""
    if giorno not in _D:
        d = dt.datetime.strptime(giorno, "%d/%m/%Y").date()
        P = {k: v for k, v in T.carica_ted((d - dt.timedelta(90)).isoformat()).items() if v[0]["publication-date"][:10] == d.isoformat() and not v[0].get("change-notice-version-identifier")}
        A = T.Anac((d - dt.timedelta(45)).isoformat()) if P else None
        out = []
        for v in P.values():
            if A.cerca(v)[0] or FUORI.search(T.uno(v[0].get("buyer-name")) + " " + T.uno(v[0].get("title-proc"))):
                continue
            a = come_anac(v[-1])
            if a["scadenza"] and a["scadenza"] < dt.date.today().isoformat():
                continue
            out.append(a)
        _D[giorno] = out
    return _D[giorno]


def per_utente(u, giorno):
    import garapronta as g, settori as S
    regs, s0, out = set(g.regioni_di(u)), u.get("settore") or "", []
    altro = s0 in S.ATTIVI
    for a in nuove(giorno):
        its = []
        for it in a["items"]:
            if altro:
                d = S.di(dict(a, id=a["id"] + str(id(it))), it)
                ok = d and d[0] == s0 and (not u.get("specialita") or set(u["specialita"]) & set(d[1]))
            else:
                ok = it["natura"] == "Lavori"
            if ok and (not regs or regs & set(S.regioni_di(a, it))):
                its.append(it)
        if its:
            out.append((a, its))
    return sorted(out, key=lambda x: -(x[0]["valore"] or 0))


def blocco(u, giorno, n=8):
    import garapronta as g, pag_settori as P
    L = per_utente(u, giorno)
    if not L:
        return ""
    r = ""
    for a, its in L[:n]:
        d, q = g.giorni_a(a["scadenza"] or "")
        quando = f"offerte entro il <b>{d:%d/%m/%Y}</b>{(' ore ' + a['ora']) if a['ora'] else ''}" if d else "scadenza nell'avviso"
        val = a["valore"] if len(its) == len(a["items"]) else sum(i["valore"] or 0 for i in its) or None
        sotto = f'{P.importo(val)}{f" in {len(its)} lotti" if len(its) > 1 else ""}{" (solo la tua zona)" if len(its) < len(a["items"]) else ""} · {quando} · <a href="{P.e(a["link"])}" style="color:{g.BLU};font-weight:600;text-decoration:none">avviso ufficiale ›</a>'
        if a["doc"]:
            sotto += f' · <a href="{P.e(a["doc"])}" style="color:{g.BLU};text-decoration:none">sito della gara ›</a>'
        r += P._riga(P.e(g._breve(a["ente"], 80)), g._breve(a["titolo"], 170), sotto)
    nota = "La categoria SOA non è scritta nell'avviso europeo: la trovi nel disciplinare. " if (u.get("settore") or "") not in __import__("settori").ATTIVI else ""
    return g.titolo_sezione("In anticipo", "Appena uscite in Gazzetta europea", "Sul portale ANAC non ci sono ancora. " + nota + "La nostra scheda completa arriva quando ANAC le pubblica.") + P._TAB.format(r, "")


if __name__ == "__main__":
    if sys.argv[1:2] == ["indice"]:
        indice()
