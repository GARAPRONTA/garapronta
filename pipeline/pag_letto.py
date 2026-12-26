"""Pezzi della scheda di impianti e servizi tecnici che vengono dalla LETTURA COMPLETA dei documenti (resoconti/ e coerenza2/)."""
import glob, html, json
import garapronta as g

e = html.escape
CSS = """@media(max-width:560px){#breve th,#breve td{display:block;width:auto;padding:0} #breve th{padding-top:12px;font-weight:650;color:#1d1d1f} #breve td{border-top:0;padding:2px 0 12px;font-size:15px}}
.att li{color:#c2410c;font-size:14px;margin:4px 0} .dc{border:1px solid #fde2d0;background:#fff8f3;border-radius:18px;padding:16px 16px 14px;margin-top:12px} .dc b{color:#c2410c}
.q{background:#fff;border:1px solid #e5e5ea;border-radius:12px;padding:12px 14px;margin-top:10px;font-size:14px;line-height:1.5}
.cit{font-size:13px;color:#3a3a3c;margin-top:8px;padding-left:10px;border-left:3px solid #fdba8c} .cit span{display:block;font-size:11px;color:#86868b;text-transform:uppercase;letter-spacing:.03em}
.cp{margin-top:10px;border:0;border-radius:99px;background:#1d1d1f;color:#fff;font:600 13px Inter,sans-serif;padding:9px 16px;cursor:pointer}
"""


def chiarire(cig, rq):
    """Contraddizioni trovate leggendo tutti i documenti: solo quelle con le frasi ritrovate parola per parola."""
    coe = g.coerenza_documenti(cig)
    if not coe or not coe.get("chiarire"):
        f2 = g._fase2(cig)
        if f2 is None or f2.get("chiarire"):      # non letta, oppure differenze non verificate: non si afferma niente
            return ""
        return ('<div class="card" id="chiarire"><h2 style="margin-top:0;color:#007aff">I documenti dicono tutti la stessa cosa?</h2><p style="color:#1f7a3f;font-weight:600">Nessuna contraddizione trovata nei documenti che abbiamo letto.</p>'
                '<p class="uff" style="margin-top:8px">Fa sempre fede il disciplinare.</p></div>')
    t = ((rq or {}).get("chiarimenti") or {}).get("termine")
    t = t.strftime("%d/%m/%Y") if hasattr(t, "strftime") else t
    dc = ""
    for i, x in enumerate(coe["chiarire"]):
        cit = "".join(f'<p class="cit"><span>{e(c.get("dove") or c.get("doc") or "")}</span>«{e(c["testo"])}»</p>' for c in x.get("citazioni") or [])
        copia = f"navigator.clipboard.writeText(document.getElementById('q{i}').innerText);this.textContent='Copiata ✓'"
        dc += (f'<div class="dc"><b>{e(x["titolo"])}</b><p class="uff" style="margin-top:4px">{e(x["dettaglio"])}</p>{cit}'
               f'<div class="q" id="q{i}">{e(x["domanda"])}</div><button class="cp" type="button" onclick="{copia}">Copia la domanda</button></div>')
    entro = f"entro il <b>{e(str(t))}</b>" if t else "entro il termine per i chiarimenti"
    return (f'<div class="card" id="chiarire"><h2 style="margin-top:0;color:#c2410c">Da chiarire prima dell\'offerta ({len(coe["chiarire"])})</h2>'
            f'<p class="uff">Punti in cui i documenti si contraddicono o non sono chiari. La domanda per l\'ente è già scritta: mandala {entro}.</p>{dc}</div>')


STUDIO = (("Requisiti", "Albo, fatturato o polizza"), ("Servizi svolti", "Servizi già svolti"), ("Gruppo di lavoro", "Le persone"), ("Garanzia", "Garanzie"), ("Sopralluogo", "Sopralluogo"), ("Subappalto", "Subappalto"))
CONTRATTO = ("Durata", "Pagamenti", "Penali")


def studio(res):
    """"Il tuo studio può partecipare?": le condizioni da controllare una per una, con le parole della scheda letta."""
    if not res.get("lavori"):
        return ""
    P = {p.get("t"): p for p in res.get("punti") or []}
    r = "".join(f'<div style="display:flex;gap:12px;padding:13px 0;border-top:1px solid #f0f0f3"><span style="flex:none;width:20px;height:20px;border:2px solid #007aff;border-radius:7px;margin-top:1px;box-sizing:border-box"></span>'
                f'<div style="font-size:14px;line-height:1.5;min-width:0"><b>{nome}</b><br>{e(P[t]["v"])}{("<small>" + e(P[t]["fonte"]) + "</small>") if P[t].get("fonte") else ""}</div></div>' for t, nome in STUDIO if (P.get(t) or {}).get("v"))
    return ('<div class="card" id="studio"><h2 style="margin-top:0;color:#007aff">Il tuo studio può partecipare?</h2><p class="uff" style="margin-bottom:10px">Controlla queste condizioni una per una. Quello che ti manca di solito si copre con un raggruppamento: '
            f'decide sempre il disciplinare.</p>{r}</div>') if r else ""


def contratto(res, luogo):
    """Luogo e tempi dell'incarico (come "Il cantiere" nelle gare di lavori)."""
    righe = [("Luogo", e(luogo))] if luogo else []
    righe += [(p["t"], e(p.get("v") or "")) for p in res.get("punti") or [] if p.get("t") in CONTRATTO and p.get("v")]
    return "".join(f"<tr><th>{t}</th><td>{v}</td></tr>" for t, v in righe)


def breve(res, tecnica=False):
    if tecnica and res.get("lavori"):      # le voci con una scheda loro non si ripetono
        gia = {t for t, _ in STUDIO} | set(CONTRATTO)
        res = dict(res, punti=[p for p in res.get("punti") or [] if p.get("t") not in gia])
    if not res.get("punti"):
        return ""
    righe = "".join(f'<tr><th>{e(p.get("t", ""))}</th><td>{e(p.get("v", ""))}{("<small>" + e(p["fonte"]) + "</small>") if p.get("fonte") else ""}</td></tr>' for p in res["punti"])
    att = "".join(f"<li>{e(x)}</li>" for x in res.get("attenzione") or [])
    return ('<div class="card" id="breve"><h2 style="margin-top:0;color:#007aff">In breve · letto dai documenti di gara</h2>'
            f'<table>{righe}</table>{f"""<h2>Attenzione</h2><ul class="att" style="padding-left:20px;margin:0">{att}</ul>""" if att else ""}</div>')


def tabelle(res):
    """ID opere con gli importi, impianti da mantenere, punteggi."""
    T = lambda x: e(str(x if x is not None else ""))
    out = ""
    if res.get("opere"):
        out += ('<div class="card" id="opere"><h2 style="margin-top:0;color:#007aff">Le opere dell\'incarico</h2><p class="uff">ID opere e importi scritti nei documenti: '
                'controlla di avere servizi svolti in questi ID.</p><table class="u" style="margin-top:8px"><tr><th>ID</th><th>Opera</th><th style="text-align:right">Importo</th></tr>' +
                "".join(f'<tr><td><b>{T(x.get("id"))}</b></td><td>{T(x.get("cosa"))}</td><td style="text-align:right{";white-space:nowrap" if len(T(x.get("importo"))) < 22 else ""}">{T(x.get("importo"))}</td></tr>' for x in res["opere"]) + "</table></div>")
    if res.get("impianti"):
        out += ('<div class="card" id="impianti"><h2 style="margin-top:0;color:#007aff">Cosa c\'è da mantenere</h2><table>' +
                "".join(f'<tr><td>{T(x.get("cosa"))}</td><td style="text-align:right"><b>{T(x.get("quanti"))}</b></td></tr>' for x in res["impianti"]) + "</table></div>")
    if res.get("chi_puo"):
        import tecnici as TT
        out += ('<div class="card" id="chi"><h2 style="margin-top:0;color:#007aff">E un professionista da solo?</h2><p class="uff">Per chi non ha uno studio con più figure: il singolo professionista iscritto al suo albo, dai requisiti scritti nei documenti. '
                'Decide sempre il disciplinare.</p>' + "".join(
                    f'<div style="padding:11px 0;border-top:1px solid #f0f0f3;font-size:14px;line-height:1.5"><b>{e(k)}</b> <span style="display:inline-block;background:{TT.NOMI[v["esito"]][2]};color:{TT.NOMI[v["esito"]][1]};'
                    f'border-radius:99px;padding:3px 10px;font-size:12px;font-weight:600;margin-left:4px">{TT.NOMI[v["esito"]][0]}</span><br>{e(v["perche"])}.</div>' for k, v in res["chi_puo"].items()) + "</div>")
    pt = [x for x in res.get("punteggi") or [] if isinstance(x.get("punti"), (int, float)) and x["punti"] > 0]
    if pt:
        mx = max(x["punti"] for x in pt)
        out += '<div class="card" id="punteggi"><h2 style="margin-top:0;color:#007aff">Dove si vincono i punti</h2>' + "".join(
            f'<div style="margin:10px 0"><div style="display:flex;justify-content:space-between;gap:12px;font-size:14px"><span>{T(x.get("criterio"))}</span><b style="white-space:nowrap;flex:none">{g.virgola(x["punti"])}</b></div>'
            f'<div style="height:6px;background:#f0f0f3;border-radius:3px;margin-top:4px"><div style="height:6px;width:{round(x["punti"] / mx * 100)}%;background:#007aff;border-radius:3px"></div></div></div>'
            for x in pt) + f'<p class="f" style="text-align:left;margin-top:12px">Punti su {g.virgola(sum(x["punti"] for x in pt))}, dai documenti di gara.</p></div>'
    return out


_R = {}


def reso(cig):
    """Scheda letta dai documenti, se c'è (per l'email)."""
    if not _R:
        _R["_"] = {}
        for f in sorted(glob.glob("resoconti/*/*/*.json"))[-60:]:
            try:
                _R.update(json.load(open(f)))
            except Exception:
                pass
    return _R.get(cig) or {}


SINTESI = (("Parcella", "La parcella, voce per voce"), ("Requisiti", "Cosa devi avere"), ("Servizi svolti", "Lavori già fatti richiesti"), ("Gruppo di lavoro", "Chi serve in squadra"), ("Criterio", "Come si vince"),
           ("Durata", "Durata"), ("Pagamenti", "Pagamenti"), ("Penali", "Penali"), ("Chiarimenti", "Domande all'ente"))


def sintesi(cig):
    """Il sunto della gara nell'email: cosa chiedono e i punti che decidono, con le parole della scheda letta dai documenti."""
    R = reso(cig)
    if not R.get("lavori"):
        return ""
    righe = ""
    for t, nome in SINTESI:
        v = [p.get("v") or "" for p in R.get("punti") or [] if p.get("t") == t]
        if v:
            righe += (f'<div style="font-size:13px;color:{g.INK};line-height:1.5;padding:9px 0;border-top:1px solid #f0f0f3"><b style="color:{g.INK2}">{nome}</b><br>'
                      + "<br>".join(e(g._breve(x, 620 if t == "Parcella" else 330)) for x in v) + "</div>")
    if R.get("opere"):
        righe += (f'<div style="font-size:13px;color:{g.INK};line-height:1.6;padding:9px 0;border-top:1px solid #f0f0f3"><b style="color:{g.INK2}">Le opere dell\'incarico</b><br>'
                  + "<br>".join(e(f'{x.get("id") or ""} · {x.get("cosa") or ""} · {x.get("importo") or ""}') for x in R["opere"][:6]) + "</div>")
    att = "".join(f'<div style="margin-top:4px">• {e(x)}</div>' for x in (R.get("attenzione") or [])[:3])
    return (f'<div style="margin-top:12px">{righe}</div>' if righe else "") + (
        f'<div style="font-size:13px;color:#c2410c;line-height:1.45;background:#fff8f3;border-radius:14px;padding:12px 14px;margin-top:8px"><b>Attenzione</b>{att}</div>' if att else "")


def in_email(cig):
    R = reso(cig)
    if not R.get("lavori"):
        return ""
    n = len((g._fase2(cig) or {}).get("chiarire") or [])
    return (f'<div style="font-size:14px;color:{g.INK};line-height:1.5;margin:12px 0 0"><b style="color:{g.BLU}">Cosa chiedono ·</b> {e(R["lavori"])}</div>' +
            (f'<div style="font-size:12px;color:#c2410c;margin-top:8px">⚠️ <b>{n} {"punto" if n == 1 else "punti"} da chiarire prima dell\'offerta</b>, con la domanda già scritta</div>' if n else ""))
