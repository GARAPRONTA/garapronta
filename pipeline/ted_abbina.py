"""Abbina gli avvisi della Gazzetta europea (tools/ted.py) a quelli ANAC già in archivio e restituisce quelli che ANAC non ha."""
import collections, datetime as dt, glob, gzip, json, re, unicodedata

VUOTE = set("""della delle dello degli dell dalla dalle nella nelle sulla sulle alla alle allo agli per con del dei gara procedura aperta appalto
affidamento servizio servizi fornitura forniture lavori europea telematica sensi art artt dlgs lgs decreto legislativo comune comuni lotto lotti
2023 2024 2025 2026 2027 anni anno mesi durata triennale quadro accordo unico operatore economico criterio offerta economicamente vantaggiosa""".split())


def uno(x):
    if isinstance(x, dict):
        x = x.get("ita") or next(iter(x.values()), "")
    if isinstance(x, list):
        x = " | ".join(str(i) for i in x)
    return re.sub(r"\s+", " ", str(x or "")).strip()


def lista(x):
    if isinstance(x, dict):
        x = x.get("ita") or next(iter(x.values()), [])
    return x if isinstance(x, list) else [x] if x else []


def parole(t):
    import html
    t = unicodedata.normalize("NFD", html.unescape(html.unescape(t or "")).lower()).encode("ascii", "ignore").decode()
    return {w for w in re.findall(r"[a-z0-9]{3,}", t) if w not in VUOTE}


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def carica_ted(dal):
    """{procedura: [avvisi, dal più vecchio]} per i soli bandi di gara."""
    P = collections.defaultdict(list)
    for f in sorted(glob.glob("data/ted/20*/*/*.json.gz")):
        if f[9:19].replace("/", "-") < dal:
            continue
        for n in json.load(gzip.open(f, "rt")):
            if n["notice-type"].startswith("cn-"):
                P[n.get("procedure-identifier") or n["publication-number"]].append(n)
    return P


class Anac:
    def __init__(s, dal):
        s.r, s.ind, s.val, s.ted, s.cig, s.freq = [], collections.defaultdict(set), collections.defaultdict(set), {}, {}, collections.Counter()
        app = {}
        for f in sorted(glob.glob("data/20*/*/*.json.gz")):
            g = f[5:15].replace("/", "-")
            if g < dal:
                continue
            for a in json.load(gzip.open(f, "rt")):
                for i in a.get("items") or []:
                    if i.get("cig"):
                        s.cig[i["cig"]] = a
                m = re.search(r"(\d+-20\d\d)", a.get("ted") or "")
                if m:
                    s.ted[m.group(1).lstrip("0")] = a
                if a.get("tipologia") in ("RISULTATI", "AFFIDAMENTI_DIRETTI_SOTTO_SOGLIA", "MODIFICHE_CONTRATTUALI", "AFFIDAMENTI_IN_HOUSE"):
                    continue
                its = a.get("items") or []
                k = a.get("appalto") or a["id"]
                x = app.get(k)
                if x is None:
                    x = app[k] = {"g": g, "a": a, "w": set(), "v": set(), "e": parole(a.get("ente")), "cf": a.get("cf_ente") or ""}
                    s.r.append(x)
                x["w"] |= parole(a.get("titolo"))
                for i in its:
                    x["w"] |= parole(i.get("descr"))
                    if num(i.get("valore")):
                        x["v"].add(round(num(i["valore"])))
                x["v"].add(round(sum(num(i.get("valore")) for i in its)))
        for n, x in enumerate(s.r):
            x["v"].discard(0)
            for w in x["w"]:
                s.ind[w].add(n)
            for v in x["v"]:
                s.val[v].add(n)

    def cerca(s, avvisi):
        """(come, avviso ANAC) oppure (None, il più simile, punteggio)"""
        for n in avvisi:
            if n["publication-number"] in s.ted:
                return "numero", s.ted[n["publication-number"]], 1
        n = avvisi[-1]
        testo = " ".join(uno(n.get(k)) for k in ("title-proc", "description-proc", "title-lot", "description-lot", "internal-identifier-lot", "internal-identifier-proc"))
        for c in re.findall(r"\b[AB][A-F0-9]{9}\b", testo):
            if c in s.cig:
                return "cig", s.cig[c], 1
        w = parole(uno(n.get("title-proc")) + " " + uno(n.get("description-proc")))
        e, cf = parole(uno(n.get("buyer-name"))), set(re.findall(r"\d{11}", uno(n.get("buyer-identifier"))))
        vv = {round(num(v)) for v in lista(n.get("estimated-value-lot")) + [n.get("estimated-value-proc")]} - {0}
        d0 = dt.date.fromisoformat(n["publication-date"][:10])
        cand = collections.Counter()
        for x in w:
            if len(s.ind.get(x, ())) < 1500:
                for i in s.ind.get(x, ()):
                    cand[i] += 1
        pv = set()
        for v in vv:
            for z in (v - 1, v, v + 1):
                pv |= s.val.get(z, set())
        best = (0, None, None)
        for i in {i for i, _ in cand.most_common(60)} | pv:
            x = s.r[i]
            gg = (dt.date.fromisoformat(x["g"]) - d0).days
            if not -60 <= gg <= 60:
                continue
            sim = len(w & x["w"]) / max(4, min(len(w), len(x["w"]))) if w and x["w"] else 0
            ente = bool(cf and x["cf"] in cf) or (len(e & x["e"]) / max(1, min(len(e), len(x["e"]))) >= .6)
            stesso = i in pv
            p = sim + .5 * ente + .6 * stesso
            ok = (stesso and (ente or sim >= .4)) or (ente and sim >= .5) or sim >= .8
            if ok and p > best[0]:
                best = (p, "ente+testo+valore", x["a"])
        if best[1]:
            return best[1], best[2], best[0]
        return None, None, 0


def mancanti(dal):
    A = Anac((dt.date.fromisoformat(dal) - dt.timedelta(60)).isoformat())
    out = []
    P = carica_ted(dal)
    conta = collections.Counter()
    for k, v in P.items():
        come, a, p = A.cerca(v)
        conta[come or "MANCA"] += 1
        if not come:
            out.append(v)
    return P, out, conta


if __name__ == "__main__":
    import sys
    P, M, c = mancanti(sys.argv[1])
    print(len(P), c)
    json.dump(M, open("/tmp/manca.json", "w"))
