"""PROVA (28/12/2026): quanto di un modulo MAI VISTO si compila da solo con i dati dell'archivio, senza regole scritte a mano per quella gara.
Riconosce i campi dall'etichetta che li precede (Il sottoscritto, nato a, codice fiscale, dell'impresa, con sede in...) e dalle tabelle
etichetta | cella vuota. Non tocca dichiarazioni, caselle e prezzi. Scrive il modulo compilato (blu) e un elenco di ogni campo: così si controlla a occhio.

Uso: busta_auto.py MODULO.docx USCITA.docx"""
import copy, json, re, sys
import docx
from docx.oxml.ns import qn

BLU = "1F4FD8"
GRUPPO = re.compile(r"[._…]+")
peso = lambda s: sum(3 if c == "…" else 1 for c in s)
T = lambda e: "".join(t.text or "" for t in e.iter(qn("w:t")))
# sezioni che si compilano solo in casi particolari: lì un campo vuoto è giusto
CASI = re.compile(r"raggruppament|consorzi|mandat|capogruppo|\bRTI\b|\bGEIE\b|\bret[ei]\b|avval|ausiliari|concordato|self.?cleaning|procura|titolare effettivo|cooptat|"
                  r"cessat|subentr|fusione|affitt|sequestr|confisca|misure|provvediment|condann|sentenz|decret|violazion|garante|IBAN|bonifico|intelligenza artificiale|pi[ùu] di una forma", re.I)


def dati(d):
    """I dati dell'archivio, spezzati come li chiedono i moduli."""
    a, p = d["azienda"], next(x for x in d["persone"] if {"titolare", "legale rappresentante", "procuratore"} & set(x["ruoli"]))
    ind = lambda s: (re.match(r"^(?P<via>.*?),\s*(?P<cap>\d{5})\s+(?P<comune>.*?)\s*\((?P<prov>[A-Z]{2})\)$", s) or re.match(r"(?P<via>.*)", s)).groupdict()
    nas = re.match(r"^(?P<comune>.*?)\s*\((?P<prov>[A-Z]{2})\)$", p["nato_a"])
    g = lambda s: "/".join(reversed(s.split("-")))
    nome, cognome = p["nome"].split(" ", 1)
    R, S = ind(p["residenza"]), ind(a["sede"])
    soa = d.get("soa") or {}
    return {"firmatario": p["nome"], "nome": nome, "cognome": cognome, "nato_comune": nas["comune"] if nas else p["nato_a"], "nato_prov": nas["prov"] if nas else None, "nato_il": g(p["nato_il"]),
            "cf_persona": p["cf"], "res_comune": R.get("comune"), "res_prov": R.get("prov"), "res_cap": R.get("cap"), "res_via": R["via"], "qualifica": next(r for r in p["ruoli"] if r != "direttore tecnico"),
            "impresa": a["nome"], "forma": a["forma"], "sede": a["sede"], "sede_comune": S.get("comune"), "sede_prov": S.get("prov"), "sede_cap": S.get("cap"), "sede_via": S["via"],
            "piva": a["piva"], "cf_impresa": a["cf"], "piva_cf": a["piva"] if a["piva"] == a["cf"] else f"{a['piva']} / {a['cf']}", "telefono": a["telefono"], "email": a["email"], "pec": a["pec"],
            "cciaa": a["cciaa"], "rea": a["rea"], "soa_numero": soa.get("numero"), "soa_organismo": soa.get("organismo"), "soa_rilascio": g(soa["rilasciata"]) if soa else None, "soa_scadenza": g(soa["scade"]) if soa else None,
            "ccnl": a.get("ccnl"), "dipendenti": str(a["dipendenti"]) if a.get("dipendenti") else None, "inps": a.get("inps"), "inail": a.get("inail"), "cassa_edile": a.get("cassa_edile")}


# (etichetta che precede lo spazio, chiave). Vale la prima che combacia; "impresa?" sceglie persona o impresa da quello che è stato appena compilato
ETICHETTE = [(r"sottoscritt\w*(?:/a)?\s*:?$", "firmatario"), (r"\bcognome\s*:?$", "cognome"), (r"\bnome\s*:?$", "nome"), (r"\bcognome e nome\s*:?$", "firmatario"),
             (r"nat\w*(?:/\w)*\s+a\s*:?$", "nato_comune"), (r"nat\w*(?:/\w)*\s+il\s*:?$", "nato_il"), (r"nat[oa/i]+ a .{2,40}\(\s*$", "nato_prov"), (r"nat[oa/i]+ a .{2,60}\)\s*,?\s*il\s*$", "nato_il"),
             (r"resident\w*\s+(?:a|in|nel comune di)\s*:?$", "res_comune"), (r"resident\w* .{2,50}\(\s*$", "res_prov"), (r"\bc\.?a\.?p\.?\s*:?$", "cap?"), (r"(?:^|\b)(?:in\s+)?via(?:/piazza)?\s*:?$", "via?"),
             (r"in qualit[àa] di\s*:?$", "qualifica"), (r"(?:dell[’']|della\s+)(?:impresa|ditta|societ[àa]|operatore economico)\s*:?$", "impresa"), (r"per l[’']operatore economico\s*:?$", "impresa"),
             (r"con sede(?: legale)?(?:\s+(?:in|a|nel comune di))?\s*:?$", "sede"), (r"\btel(?:efono)?\.?\s*:?$", "telefono"), (r"\bp\.?\s?e\.?\s?c\.?\s*:?$", "pec"), (r"posta elettronica certificata\s*:?$", "pec"),
             (r"\be-?\s?mail\s*:?$", "email"), (r"partita iva\s*:?$|p\.\s?iva\s*:?$", "piva"), (r"codice fiscale\s*:?$|\bc\.\s?f\.\s*:?$", "cf?"),
             (r"camera di commercio(?:.{0,40})? di\s*:?$|c\.?c\.?i\.?a\.?a\.?(?: di)?\s*:?$", "cciaa"), (r"\br\.?e\.?a\.?\s*(?:n\.?)?\s*:?$", "rea"), (r"\bc\.?c\.?n\.?l\.?\s*:?$", "ccnl")]
TABELLA = [(r"^denominazione", "impresa"), (r"^ragione sociale", "impresa"), (r"^tipologia societaria|^forma giuridica", "forma"), (r"^partita iva\s*/\s*codice fiscale|^codice fiscale\s*/\s*partita iva", "piva_cf"),
           (r"^partita iva", "piva"), (r"^codice fiscale", "cf_impresa"), (r"^sede legale", "sede"), (r"^pec|^domicilio digitale", "pec"), (r"^telefono", "telefono"), (r"^e-?mail", "email")]


def scrivi(p, a, b, valore):
    """Mette `valore` (blu) al posto dei caratteri a..b del paragrafo, anche se lo spazio è spezzato in più pezzi di testo."""
    pos, fatto = 0, False
    for r in list(p.iter(qn("w:r"))):
        for t in r.findall(qn("w:t")):
            s, i, j = t.text or "", pos, pos + len(t.text or "")
            pos = j
            if j <= a or i >= b:
                continue
            prima, dopo = s[:max(a - i, 0)], s[b - i:] if b < j else ""
            if fatto:
                t.text = prima + dopo
                continue
            fatto = True
            pezzi = [(prima, 0), (valore, 1), (dopo, 0)]
            for testo, blu in pezzi:
                if not testo:
                    continue
                x = copy.deepcopy(r)
                for altro in x.findall(qn("w:t"))[1:]:
                    x.remove(altro)
                y = x.find(qn("w:t")); y.text = testo; y.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                if blu:
                    run = docx.text.run.Run(x, None); run.font.color.rgb = docx.shared.RGBColor.from_string(BLU); run.font.underline = False
                r.addprevious(x)
            t.text = ""
    return fatto


def compila(sorgente, uscita, D):
    d = docx.Document(sorgente)
    V, rap, ultimo, usati = dati(D), [], "persona", set()
    for t in d.tables:                                   # tabelle etichetta | cella vuota
        for row in t.rows:
            c = row.cells
            if len(c) < 2 or c[0]._tc is c[1]._tc or c[1].text.strip():
                continue
            et = re.sub(r"\s+", " ", c[0].text).strip().lower()
            if not et:
                continue
            k = next((k for rx, k in TABELLA if re.search(rx, et)), None)
            if k and V.get(k):
                run = c[1].paragraphs[0].add_run(V[k]); run.font.color.rgb = docx.shared.RGBColor.from_string(BLU)
                rap.append(("dati", et[:40], V[k]))
            else:
                rap.append(("resta", et[:60], "(cella di tabella)"))
    for p in d.element.body.iter(qn("w:p")):
        while True:                                       # uno spazio alla volta: dopo ogni scrittura le posizioni cambiano
            s = T(p)
            G = [m for m in GRUPPO.finditer(s) if peso(m[0]) >= 5 and not getattr(m, "_visto", 0)]
            G = [m for m in G if (m.start(), m.end()) not in p.__dict__.setdefault("_saltati", set())] if hasattr(p, "__dict__") else G
            G = [m for m in G if m.start() >= getattr(compila, "_da", 0)]
            if not G:
                compila._da = 0
                break
            m = G[0]
            prima = re.sub(r"\s+", " ", s[:m.start()]).lower()[-70:]
            k = next((k for rx, k in ETICHETTE if re.search(rx, prima.strip())), None)
            if k == "cf?":
                k = "cf_impresa" if ultimo == "impresa" else "cf_persona"
            if k == "cap?":
                k = "sede_cap" if ultimo == "impresa" else "res_cap"
            if k == "via?":
                k = "sede_via" if ultimo == "impresa" else "res_via"
            if k in ("impresa", "sede", "piva"):
                ultimo = "impresa"
            if k in ("firmatario", "cognome", "nato_comune"):
                ultimo = "persona"
            v = V.get(k) if k else None
            # PRUDENZA (prova del 28/12 su tre gare): un dato si scrive una volta sola e mai nelle sezioni dei casi particolari. Senza questa regola
            # il programma metteva la ditta al posto dell'impresa ausiliaria e ripeteva chi firma in tutti i riquadri dei titolari effettivi.
            if v and (k in usati or CASI.search(s)):
                v = None
            if v:
                usati.add(k)
            contesto = re.sub(r"\s+", " ", s[max(0, m.start() - 55):m.start()]).strip()
            if v and scrivi(p, m.start(), m.end(), v):
                rap.append(("dati", contesto, v))
                compila._da = m.start() + len(v)
            else:
                rap.append(("caso" if CASI.search(s) else "resta", contesto, k or ""))
                compila._da = m.end()
    d.save(uscita)
    return rap


if __name__ == "__main__":
    sys.path.insert(0, "server")
    import archivio
    R = compila(sys.argv[1], sys.argv[2], archivio.ESEMPIO)
    json.dump(R, open(sys.argv[2] + ".json", "w"), ensure_ascii=False, indent=1)
