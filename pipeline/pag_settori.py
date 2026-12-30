"""Scheda web ed email dei settori "Impianti e manutenzioni" e "Servizi tecnici" (dal 25/12/2026).
Tutti i numeri vengono dagli avvisi ANAC degli ultimi 12 mesi (indici/settori.json.gz) o dai documenti della gara. Mai consigli sul ribasso."""
import glob, gzip, html, json, os, re
from collections import Counter
from datetime import date, datetime, timedelta
import garapronta as g, pag_letto as PL, settori as S, tecnici as TT

e = html.escape
ARIA = "Avvisi ANAC degli ultimi 12 mesi (CC BY 4.0)"
_I = {}


def indice():
    if not _I:
        try:
            _I.update(json.load(gzip.open("indici/settori.json.gz", "rt")))
        except Exception:
            _I.update({"enti": {s: {} for s in S.ATTIVI}, "esiti": {s: [] for s in S.ATTIVI}, "scadono": [], "fatto": ""})
    return _I


def chiave(a):
    n = g._nome(a.get("ente"))
    return a.get("cf_ente") or (indice().get("alias") or {}).get(n) or n


def docs_di(cig):
    for f in sorted(glob.glob(f"testi/*/*/*/{cig}/testi.json.gz"), reverse=True)[:1]:
        try:
            return json.load(gzip.open(f, "rt"))
        except Exception:
            pass
    return []


def gg_it(s):
    s = (s or "").replace("/", "-")[:10]
    return f"{s[8:10]}/{s[5:7]}/{s[:4]}" if len(s) == 10 else s


_BUROCRAZIA = re.compile(r"^.{0,60}?\b(?:procedura|gara|affidamento|avviso|appalto|indagine|manifestazione|accordo quadro|richiesta)\b.{0,330}?\b(?:relativ[oiae] (?:a(?:i|l|gli|lla|lle|d)?\b|all[’'])|"
                         r"collegat[ie]\b[^“\"]{0,12}(?=[“\"-]\s*[“\"]?intervent)|altri servizi - (?=intervent)|inerent[ei] (?:a(?:i|l|gli|lla|lle)\b |all[’'] ?|la |il |i |gli |le |l[’'] ?)?|riguardant[ei] (?:la |il |i |gli |le |l[’'] ?)?|avente ad oggetto:? ?(?:la |il |i |l[’'] ?)?|denominat[oaie]\b)\s*[:\"“”«']*\s*", re.I)


def succo(t):
    """Toglie la formula burocratica iniziale quando dopo resta un oggetto vero: "Procedura aperta per ... relativi a: Messa in sicurezza..." -> "Messa in sicurezza..."."""
    r = _BUROCRAZIA.sub("", t, count=1).strip(" .-–:;\"'“”_«»")
    r = re.sub(r"^(?:del|dei|della|delle|di|un|ad|al|all[’'])\s+(?=[A-Za-z])", "", r if len(r) >= 30 else t)
    return r[:1].upper() + r[1:]


def titolo_di(a, it):
    d, t = g.pulito(it.get("descr") or ""), g.pulito(a.get("titolo") or "")
    corto = lambda x: len(x) < 25 or re.match(r"(?:lotto|\d+ - lotto)\b.{0,45}$", x, re.I)
    if corto(d) and t:
        return f"{succo(t)} — {d}" if d and d.lower() not in t.lower() else succo(t)
    if corto(d) and it.get("cpv"):          # "Lotto 1" e nient'altro: si dice almeno il tipo di servizio (CPV)
        return f'{it["cpv"]}{" — " + d if d else ""}'
    return succo(d or t or "Servizio")


def importo(v):
    return g.euro(v) if v else "importo non indicato"


def gruppi(righe):
    """Lotti della stessa gara in una riga sola: [(avviso, lotto principale, specialità, quanti lotti, importo totale)]."""
    G = {}
    for a, it, sp in righe:
        G.setdefault((a.get("appalto") or a.get("id"), a.get("ente"), str(g.scad_di(it, a))[:10]), []).append((a, it, sp))
    out = []
    for l in G.values():
        a, it, _ = max(l, key=lambda x: x[1].get("valore") or 0)
        out.append((a, it, list(dict.fromkeys(s for x in l for s in x[2])), len(l), sum(x[1].get("valore") or 0 for x in l)))
    return sorted(out, key=lambda x: -x[4])


def simili(a, it, settore, spec, n=6):
    """Gare concluse più vicine a questa: stessa specialità; poi stesso ente, stessa regione, importo simile. Con il ribasso scritto da ANAC."""
    regs, v = set(S.regioni_di(a, it)), it.get("valore") or 0
    out = []
    for x in indice()["esiti"][settore]:
        if x["cig"] == it.get("cig") or x["rb"] is None or not set(x["sp"]) & set(spec) or (x["nat"] or "").lower() != (it.get("natura") or "").lower():
            continue
        rap = (x["v"] or 1) / v if v else 1
        if not .2 <= rap <= 5:
            continue
        p = 4 * (x["cf"] == chiave(a)) + 2 * bool(regs & set(x["reg"])) + len(set(x["sp"]) & set(spec)) / max(1, len(set(x["sp"]) | set(spec))) + (1 if .5 <= rap <= 2 else 0)
        out.append((p, x["g"], x))
    out.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [x[2] for x in out if x[0] >= 2][:n]


def blocco_ente(a, settore, spec):
    x = indice()["enti"][settore].get(chiave(a))
    cosa = "incarichi tecnici" if settore == S.TECNICI else "contratti di impianti e manutenzioni"
    if not x:
        return (f'<div class="card" id="ente"><h2 style="margin-top:0;color:#007aff">Questo ente</h2><p class="uff">Negli ultimi 12 mesi su ANAC non risultano '
                f'almeno 2 {cosa} affidati da {e(a.get("ente") or "questo ente")}: non c\'è uno storico da mostrare.</p></div>')
    ult = sorted(x["ult"], key=lambda r: (not set(r[4]) & set(spec), ), )[:5]
    righe = "".join(f'<tr><td>{e(g._breve(succo(g.pulito(r[1])), 130))}<small style="font-size:12px"><b style="color:#1d1d1f">{e(g.pubblico(r[2]))}</b> · {gg_it(r[0])} · {"dopo gara" if r[5] == "R" else "senza gara"}</small></td>'
                    f'<td style="text-align:right;white-space:nowrap">{importo(r[3])}</td></tr>' for r in ult)
    top = x["chi"][0] if x["chi"] else None
    frase = ""
    if top and x["n"] >= 5:
        q = round(top[1] / x["n"] * 100)
        frase = (f'Un solo nome ne ha presi il {q}%: <b>{e(g.pubblico(top[0]))}</b>.' if q >= 40 else
                 f'Li ha divisi tra <b>{x["diversi"]} {"professionisti e studi" if settore == S.TECNICI else "imprese"}</b>: nessuno ne ha più del {q}%.')
    return (f'<div class="card" id="ente"><h2 style="margin-top:0;color:#007aff">A chi affida questo ente</h2>'
            f'<p>Negli ultimi 12 mesi {e(a.get("ente") or "l’ente")} ha affidato <b>{x["n"]} {cosa}</b> per {g.euro(x["val"])}. {frase}</p>'
            f'<div style="overflow-x:auto"><table class="u" style="margin-top:10px"><tr><th>Ultimi affidati e a chi</th><th style="text-align:right">Importo</th></tr>{righe}</table></div>'
            f'<p class="f" style="text-align:left;margin-top:12px">{ARIA}.</p></div>')


def blocco_simili(a, it, settore, spec):
    L = simili(a, it, settore, spec)
    if len(L) < 3:
        return ('<div class="card" id="simili"><h2 style="margin-top:0;color:#007aff">Gare simili già concluse</h2><p class="uff">Negli ultimi 12 mesi non ce ne sono '
                'almeno 3 abbastanza vicine a questa: meglio nessun numero che un numero generico.</p></div>')
    righe = "".join(f'<tr><td>{e(g._breve(succo(g.pulito(x["t"])), 130))}<small style="font-size:12px">{e(x["ente"] or "")} · {gg_it(x["g"])}<br>Vinta da <b style="color:#1d1d1f">{e(g.pubblico(x["chi"][0]))}{" + altri" if len(x["chi"]) > 1 else ""}</b></small></td>'
                    f'<td style="text-align:right;white-space:nowrap"><b style="font-size:15px">{g.virgola(x["rb"])}%</b><small style="font-size:12px">su {g.euro(x["v"])}</small></td></tr>' for x in L)
    nota = (" Nei servizi tecnici il ribasso è calcolato da noi come differenza tra importo e offerta vincente: può riguardare anche solo la parte ribassabile."
            if settore == S.TECNICI else "")
    return (f'<div class="card" id="simili"><h2 style="margin-top:0;color:#007aff">Gare simili già concluse</h2><p class="uff">Stesso tipo di '
            f'{"incarico" if settore == S.TECNICI else "impianto"}, importo vicino, prima dello stesso ente o della stessa regione. Sono fatti, non un consiglio d\'offerta.</p>'
            f'<div style="overflow-x:auto"><table class="u" style="margin-top:10px"><tr><th>Gara e vincitore</th><th style="text-align:right">Ribasso</th></tr>{righe}</table></div>'
            f'<p class="f" style="text-align:left;margin-top:12px">{ARIA}.{nota}</p></div>')


def quota_ribassabile(docs):
    """(importo fisso, importo ribassabile) scritti nel disciplinare, solo se non ci sono versioni diverse."""
    fissi, rib = set(), set()
    for d in docs:
        if d.get("tipo") not in ("bando", "disciplinare", "lettera_invito", "avviso"):
            continue
        t = re.sub(r"\s+", " ", d.get("testo") or "")
        for m in re.finditer(r"(non )?soggett[oi] a ribasso[^€\d]{0,40}€?\s*(\d{1,3}(?:\.\d{3})+,\d\d)", t, re.I):
            (fissi if m[1] else rib).add(float(m[2].replace(".", "").replace(",", ".")))
    return (next(iter(fissi)) if len(fissi) == 1 else None, next(iter(rib)) if len(rib) == 1 else None)


def blocco_compenso(it, docs):
    """Regole del compenso dei servizi di ingegneria e architettura (art. 41, commi 15-15 quater, d.lgs. 36/2023 dopo il correttivo 209/2024).
    Gli importi della gara si scrivono solo se letti nel disciplinare: la quota ribassabile cambia da ente a ente (ASL Avezzano: 21,8%, solo le spese)."""
    v = it.get("valore") or 0
    if not v:
        return ""
    fisso, rib = quota_ribassabile(docs)
    if fisso and rib and abs(fisso + rib - v) <= max(2, .001 * v):
        corpo = (f'<p>In questa gara il ribasso si fa solo su <b>{g.euro(rib)}</b> ({g.virgola(round(rib / v * 100, 1))}% dell\'importo). '
                 f'Gli altri <b>{g.euro(fisso)}</b> sono fissi: li prendi per intero.</p><p class="uff" style="margin-top:8px">Importi scritti nel disciplinare.</p>')
    elif v >= 140_000:
        corpo = ('<p>Da 140.000 € in su, di regola il <b>65% dell\'importo è a prezzo fisso</b> e il ribasso si può fare solo sul restante 35%. '
                 'Il prezzo non può valere più di 30 punti su 100: conta soprattutto l\'offerta tecnica. La quota ribassabile di questa gara è nel disciplinare: '
                 'alcuni enti fanno ribassare solo le spese.</p>')
    else:
        corpo = ('<p>Sotto i 140.000 € l\'ente può affidare l\'incarico direttamente: il compenso si calcola con i parametri dell\'allegato I.13 '
                 'e può essere ridotto <b>al massimo del 20%</b>.</p>')
    return ('<div class="card" id="compenso"><h2 style="margin-top:0;color:#007aff">Il compenso</h2>' + corpo +
            '<p class="f" style="text-align:left;margin-top:12px">Regola per i servizi di ingegneria e architettura: art. 41, commi 15-bis e 15-quater, d.lgs. 36/2023.</p></div>')


def blocco_opere(docs):
    c = S.id_opere(docs)
    if not c:
        return ""
    righe = "".join(f'<tr><th>{e(k)}</th><td>{e(S.ID_OPERE[k.split(".")[0]])}</td></tr>' for k in sorted(c, key=lambda k: -c[k]))
    return ('<div class="card" id="opere"><h2 style="margin-top:0;color:#007aff">ID opere citati nei documenti</h2><p class="uff">Sono le categorie dei servizi tecnici: '
            'controlla di avere servizi svolti in questi ID (o in quelli equivalenti più complessi).</p>'
            f'<table style="margin-top:8px">{righe}</table><p class="f" style="text-align:left;margin-top:12px">Letti in automatico dai documenti di gara: gli importi richiesti per ogni ID sono nel disciplinare.</p></div>')


def pagina(a, it, tipo):
    settore, spec = S.di(a, it)
    cig, docs = it.get("cig") or "", docs_di(it.get("cig") or "")
    tit, ver = titolo_di(a, it), g.campi_in_verifica(cig)
    res, avviso_doc = g.resoconto_certo(it)
    luogo = " · ".join(dict.fromkeys(x for x in [it.get("istat") and str(it["istat"]).title(), ", ".join(S.regioni_di(a, it))] if x))
    uff = " — ".join(dict.fromkeys(x for x in (re.sub(r"\s+", " ", a.get("titolo") or "").strip(), re.sub(r"\s+", " ", it.get("descr") or "").strip()) if x)) or tit
    fratelli = [x for x in a.get("items") or [] if x.get("cig") and x["cig"] != cig and S.di(a, x)]
    lotti = ""
    if fratelli:
        nomi = [succo(g.pulito(x.get("descr") or "Lotto")) for x in fratelli]
        com = os.path.commonprefix([n.lower() for n in nomi + [succo(g.pulito(it.get("descr") or ""))]]) if len(nomi) > 1 else ""
        taglio = com.rfind(" ") + 1 if len(com) > 40 else 0
        rr = [f'<tr><td><a href="{e(x["cig"])}.html" style="color:#007aff;text-decoration:none">{e(g._breve((n[taglio:taglio + 1].upper() + n[taglio + 1:]) or n, 130))}</a><small>CIG {e(x["cig"])}</small></td>'
              f'<td style="text-align:right;white-space:nowrap">{importo(x.get("valore"))}</td></tr>' for x, n in zip(fratelli, nomi)]
        lotti = (f'<div class="card" id="lotti"><h2 style="margin-top:0;color:#007aff">Gli altri lotti della gara ({len(fratelli)})</h2><table>{"".join(rr[:5])}</table>' +
                 (f'<details style="margin-top:8px"><summary style="cursor:pointer;color:#007aff;font-weight:600;font-size:14px">Vedi tutti</summary><table>{"".join(rr[5:])}</table></details>' if len(rr) > 5 else "") + "</div>")
    d, gg = g.giorni_a(g.scad_di(it, a) or "")
    ora = d and (d.hour, d.minute) != (0, 0)
    scad = (f"{d:%d/%m/%Y %H:%M}" if ora else f"{d:%d/%m/%Y}") + (f" · tra {gg} giorni" if gg >= 0 else " · scaduta") if d else "Non indicata"
    if "scadenza" in ver:
        scad = "in verifica · controlla sul portale dell'ente"
    elif d and "ora" in ver:
        scad = f"{d:%d/%m/%Y} · ora in verifica"
    manca = g.riga_non_pubblicati(it) if res else ""
    rq = {k: v for k, v in (g.requisiti_gara(it) or {}).items() if k in ("sopralluogo", "chiarimenti")}
    date_ = g.blocco_date(a, it, rq)
    dur = S.durata(docs)
    date_ = re.sub(r'<h2>Il cantiere</h2>.*?(?=<p class="f")', f'<h2>Il contratto</h2><table><tr><th>Durata</th><td>{e(dur)}</td></tr></table>' if dur else "", date_, flags=re.S)
    tecn = settore == S.TECNICI
    if tecn and res.get("lavori"):
        con = PL.contratto(res, luogo)
        date_ = re.sub(r'<h2>Il contratto</h2><table>.*?</table>', "", date_, flags=re.S)
        date_ = re.sub(r'(?=<p class="f")', lambda m: f"<h2>L'incarico</h2><table>{con}</table>", date_, count=1) if con and '<p class="f"' in date_ else date_
    crit = {"prezzo": "Prezzo più basso", "oepv": "Qualità e prezzo (offerta economicamente più vantaggiosa)"}.get(g.criterio(it))
    r = g._RAPPORTI.get(cig) or {}
    n_doc = f'{len(docs)} documenti scaricati e letti dal programma' if docs else "Non ancora scaricati: aprili dal portale"
    elenco = "".join(f"<li>{e(x)}</li>" for x in dict.fromkeys(re.sub(r"^.*/", "", x.get("nome") or "") for x in docs[:60]) if x and "PAGINA DELLA GARA" not in x)
    conto = TT.blocco_conto(it, res, docs) if tecn else ""
    corpo = f"""<div class="card"><div class="ente">{e(a.get("ente") or "")}{(" · " + e(luogo)) if luogo else ""}</div>
<h1>{e(res.get("titolo") or g._breve(tit, 190))}</h1><div class="imp">{importo(it.get("valore"))}</div>
<span class="pill b">{"Indagine di mercato · candidati per essere invitato" if tipo == "indagine" else "Gara aperta"}</span>{"".join(f'<span class="pill">{e(x)}</span>' for x in spec)}<span class="pill">Scadenza {e(scad)}</span>
{f'<h2>Cosa chiedono</h2><p>{e(res["lavori"])}</p>' if res.get("lavori") else ""}
{f'<p style="color:#c2410c;font-size:14px;margin-top:14px">⏳ {e(avviso_doc)}</p>' if avviso_doc and not res else ""}
{f'<p style="color:#b45309;font-size:14px;margin-top:14px"><b>📄 Cosa manca ·</b> {e(manca)}</p>' if manca else ""}
<h2>Oggetto ufficiale</h2><p class="uff">{e(uff)}</p>
<div style="margin-top:22px"><a class="btn" style="margin-right:8px" href="{e(a.get("link") or g.SITE)}">Apri i documenti di gara</a>
{f'<a class="btn" style="background:#f0f0f3;color:#1d1d1f;margin-right:8px" href="{e(g.url_anac(a))}">Avviso ufficiale ANAC</a>' if g.url_anac(a) else ''}</div></div>
{PL.studio(res) if tecn else ""}
{PL.breve(res, tecn)}
{date_}
{PL.tabelle(res)}
{TT.blocco_squadra(a, it, res) if tecn else ""}
{PL.chiarire(cig, rq) if res else ""}
{lotti}
{blocco_opere(docs) if settore == S.TECNICI and not res.get("opere") else ""}
{conto or (blocco_compenso(it, docs)) if tecn and not re.search("concorso di (?:progettazione|idee)", uff, re.I) else ""}
{blocco_ente(a, settore, spec)}
{TT.blocco_ribassi(a, it, spec) if tecn else ""}
{blocco_simili(a, it, settore, spec)}
<div class="card"><table><tr><th>Ente</th><td>{e(a.get("ente") or "")}</td></tr><tr><th>CIG</th><td>{e(cig)}</td></tr>
<tr><th>Settore</th><td>{e(settore)}</td></tr>{f'<tr><th>Categoria CPV</th><td>{e(str(it.get("cpv")))}</td></tr>' if it.get("cpv") else ""}
<tr><th>Procedura</th><td>{e(a.get("procedura") or ("Indagine di mercato" if tipo == "indagine" else "Bando"))}</td></tr>{f"<tr><th>Criterio</th><td>{e(crit)}</td></tr>" if crit else ""}
<tr><th>Pubblicata</th><td>{gg_it(a.get("pubblicato"))}</td></tr><tr><th>Documenti</th><td>{n_doc}{f'<details style="margin-top:6px"><summary style="cursor:pointer;color:#007aff">Elenco</summary><ul style="padding-left:18px;font-size:13px">{elenco}</ul></details>' if elenco else ""}</td></tr></table></div>
<p class="f">Fonte: Piattaforma di pubblicità legale ANAC (CC BY 4.0). Controlla sempre i documenti ufficiali prima di partecipare. · <a href="{g.SITE}privacy.html" style="color:#86868b">Privacy</a></p>"""
    return f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">{g.ICONE}<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(g._breve(res.get("titolo") or tit, 90))} · GaraPronta</title><meta name="robots" content="noindex">
<link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,400..700&display=swap" rel="stylesheet"><style>{CSS}{PL.CSS}</style></head><body><div class="w">
<header><a href="{g.SITE}">{g.LOGO}GaraPronta</a></header>
{corpo}
</div></body></html>"""


CSS = """body{margin:0;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#1d1d1f;background:#f5f5f7;line-height:1.55;-webkit-font-smoothing:antialiased;overflow-wrap:anywhere}
.w{max-width:760px;margin:0 auto;padding:0 18px 50px} header{padding:22px 0} header a{font-weight:650;color:#1d1d1f;text-decoration:none}
.card{background:#fff;border:1px solid #e5e5ea;border-radius:26px;padding:28px 26px;margin-bottom:16px}
.ente{font-size:13px;color:#86868b} h1{font-size:28px;letter-spacing:-.03em;line-height:1.15;margin:6px 0 14px}
.imp{font-size:34px;font-weight:700;letter-spacing:-.03em} .pill{display:inline-block;background:#f0f0f3;border-radius:99px;padding:6px 12px;font-size:13px;font-weight:600;margin:10px 6px 0 0}
.pill.b{background:#e8f1ff;color:#007aff} h2{font-size:17px;margin:22px 0 6px} p{margin:0;font-size:15px}
.uff{color:#6e6e73;font-size:14px} table{width:100%;border-collapse:collapse} th{text-align:left;vertical-align:top;font-size:13px;color:#6e6e73;font-weight:500;padding:9px 12px 9px 0;width:120px;border-top:1px solid #f0f0f3}
td{font-size:14px;padding:9px 0;border-top:1px solid #f0f0f3} small{display:block;color:#86868b;font-size:11px;margin-top:2px}
.btn{display:inline-block;background:#007aff;color:#fff;text-decoration:none;font-weight:600;border-radius:99px;padding:12px 22px;margin-top:8px} .f{font-size:12px;color:#86868b;text-align:center}
table.u th{width:auto;font-size:11px;padding:6px 8px 6px 0} table.u td{font-size:13px;padding:9px 8px 9px 0;vertical-align:top}"""


# ================================================================ scelta per l'iscritto
def scegli(avvisi, u):
    """Avvisi del giorno per un iscritto di questi settori. u: settore, regione, specialita (vuota = tutte)."""
    sett, regs = u["settore"], set(g.regioni_di(u))
    vuole = set(u.get("specialita") or [])
    out = {k: [] for k in ("bandi", "indagini", "elenchi", "diretti", "esiti", "partner")}
    for a in avvisi:
        if a.get("tipo") != "avviso":
            continue
        t = a.get("tipologia") or ""
        k = ("bandi" if t == "BANDI" else "indagini" if t.startswith("INDAGINI") else "elenchi" if t in ("ELENCHI_OPERATORI_ECONOMICI", "SISTEMI_DI_QUALIFICAZIONE") else
             "diretti" if t.startswith("AFFIDAMENTI_DIR") else "esiti" if t == "RISULTATI" else None)
        for it in (a.get("items") or []) if k else []:
            d = S.di(a, it)
            sp = S.cerca_partner(it) if not d and sett == S.IMPIANTI and k in ("bandi", "indagini") else []
            if sp and (not vuole or vuole & set(sp)) and (not regs or regs & set(S.regioni_di(a, it))):
                out["partner"].append((a, it, sp))
            if not d or d[0] != sett or (vuole and not vuole & set(d[1])) or (regs and not regs & set(S.regioni_di(a, it))):
                continue
            if k in ("diretti", "esiti") and not it.get("aggiudicatari"):
                continue
            out[k].append((a, it, d[1]))
    for k in out:
        out[k].sort(key=lambda r: -(r[1].get("valore") or 0))
    return out


def in_scadenza(u, n=8):
    regs, vuole = set(g.regioni_di(u)), set(u.get("specialita") or [])
    L = [x for x in indice()["scadono"] if (not regs or regs & set(x["reg"])) and (not vuole or vuole & set(x["sp"])) and x["fine"] >= str(date.today())]
    return sorted(L, key=lambda x: (x["fine"][:7], -(x["v"] or 0)))[:n], len(L)


def senza_progetto(u, n=8):
    """Opere pubbliche finanziate (OpenCUP) per cui ANAC non registra né un incarico di progettazione né la gara: le più recenti e probabili."""
    import arrivo as A
    regs = {A.slug(r) for r in g.regioni_di(u)}
    L = [x for reg, d in A.regioni().items() if not regs or A.slug(reg) in regs for x in d["lavori"]
         if not x.get("prog") and 150_000 <= (x.get("costo") or 0) <= 20_000_000 and (x.get("p12") or 0) >= 20 and x.get("tente") != "privato"
         and x.get("tip") != "MANUTENZIONE ORDINARIA" and not re.search(r"sfalci|verde|pulizia|sgombero neve|segnaletica|asfaltatur|bitumatur", x["t"], re.I)]
    pv = TT._kp(u.get("provincia"))      # prima le opere nella provincia dell'iscritto
    com = TT._province()[0] if pv else {}
    qui = lambda x: bool(pv) and any(com.get(TT._k(c)) == pv for c in x.get("comuni") or [])
    return sorted(L, key=lambda x: (qui(x), x.get("gen") or "", x.get("p12") or 0), reverse=True)[:n], len(L)


def enti_attivi(u, n=8):
    regs, vuole = set(g.regioni_di(u)), set(u.get("specialita") or [])
    L = [dict(x, m=sum(v for k, v in x["sp"].items() if k in vuole) if vuole else x["n"]) for x in indice()["enti"][u["settore"]].values() if not regs or x["reg"] in regs]
    return sorted([x for x in L if x["m"]], key=lambda x: -x["m"])[:n]


# ================================================================ email
_TAB = '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:4px 22px 14px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0">{}</table>{}</td></tr></table>'


def _tile(*a):
    return g.tile(*a, larg="33%")


def _riga(sopra, titolo, sotto, link=None):
    t = f'<a href="{e(link)}" style="color:{g.INK};text-decoration:none">{e(titolo)}</a>' if link else e(titolo)
    return (f'<tr><td style="padding:12px 0;border-top:1px solid #f0f0f3"><div style="font-size:12px;color:{g.INK3}">{sopra}</div>'
            f'<div style="font-size:14px;color:{g.INK};margin:3px 0;line-height:1.35">{t}</div><div style="font-size:12px;color:{g.INK2};line-height:1.45">{sotto}</div></td></tr>')


def _scheda(a, it, spec, tipo, lotti=1, tot=0, prof="", corta=False):
    luogo = " · ".join(dict.fromkeys(x for x in [it.get("istat") and str(it["istat"]).title(), ", ".join(S.regioni_di(a, it)[:3])] if x))
    link = g.url_scheda(it)
    x = indice()["enti"][S.di(a, it)[0]].get(chiave(a))
    ente = (f'<div style="font-size:12px;color:{g.INK2};margin-top:10px">🏛️ Quest\'ente ha affidato <b>{x["n"]}</b> {"incarichi tecnici" if S.di(a, it)[0] == S.TECNICI else "contratti di impianti"} '
            f'in 12 mesi a <b>{x["diversi"]}</b> {"studi e professionisti diversi" if S.di(a, it)[0] == S.TECNICI else "imprese diverse"}. <a href="{e(link)}#ente" style="color:{g.BLU};text-decoration:none;font-weight:600">Vedi a chi ›</a></div>') if x and x["n"] >= 3 else ""
    letto = PL.in_email(it.get("cig"))
    if corta:      # 30/12/2026: email corta. Il sunto resta, in due righe; l'analisi intera è nella scheda
        R_, nch = PL.reso(it.get("cig")), len((g._fase2(it.get("cig")) or {}).get("chiarire") or [])
        letto = ((f'<div style="font-size:14px;color:{g.INK2};line-height:1.5;margin:12px 0 0">{e(g._breve(R_["lavori"], 170))}</div>' if R_.get("lavori") else "") +
                 (f'<div style="font-size:13px;margin-top:8px"><a href="{e(link)}#chiarire" style="color:#c2410c;text-decoration:none">{nch} {"punto" if nch == 1 else "punti"} da chiarire prima dell\'offerta ›</a></div>' if nch else ""))
        ente = ""
    return f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 12px;background:#ffffff;border-radius:22px;border:1px solid #ececf0">
<tr><td style="padding:20px 22px;border-left:4px solid {g.BLU if tipo == "indagine" else "#34c759"};border-radius:22px">
<div style="font-size:12px;color:{g.INK3};margin-bottom:6px">{e(a.get("ente") or "")}{(" · " + e(luogo)) if luogo else ""}</div>
<div style="font-size:17px;font-weight:650;line-height:1.3;color:{g.INK};letter-spacing:-.01em;margin-bottom:12px"><a href="{e(link)}" style="color:{g.INK};text-decoration:none">{e(g._breve(PL.reso(it.get("cig")).get("titolo") or titolo_di(a, it), 170))}</a></div>
<div style="font-size:26px;font-weight:700;letter-spacing:-.03em;color:{g.INK}">{importo(tot or it.get("valore"))}{f'<span style="font-size:13px;font-weight:500;letter-spacing:0;color:{g.INK2}"> in {lotti} lotti</span>' if lotti > 1 else ""}</div>
<div style="margin-top:10px;line-height:2.2">{"".join(g.pill(e(s), g.INK2, "#f0f0f3") + " " for s in spec)}{g.scad_pill(g.scad_di(it, a), it.get("cig"))}</div>{TT.riga_chi(prof, a, it, PL.reso(it.get("cig")))}{letto}{"" if corta else PL.sintesi(it.get("cig"))}{ente}
<div style="margin-top:16px"><a href="{e(link)}" style="display:inline-block;background:{g.BLU};border-radius:999px;padding:10px 18px;color:#ffffff;font-size:14px;font-weight:600;text-decoration:none">Apri la scheda</a>
&nbsp; <a href="{e(a.get("link") or g.SITE)}" style="font-size:12px;color:{g.INK2};text-decoration:none">Documenti ›</a></div></td></tr></table>"""


def email(u, sel, aperte, giorno):
    """sel = scegli(avvisi di ieri); aperte = [(giorno, avviso, item, specialità)] ancora aperte. Restituisce (html, numero di occasioni nuove)."""
    tec = u["settore"] == S.TECNICI
    b, i, el = gruppi(sel["bandi"]), gruppi(sel["indagini"]), sel["elenchi"]
    n, gg = len(b) + len(i), datetime.strptime(giorno, "%d/%m/%Y")
    mesi = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
    chi = "professionisti" if tec else "imprese"
    prof = (u.get("professione") or "") if tec else ""
    vic, vic_enti, vic_gg = TT.vicini(u) if prof else ([], [], 0)
    dove = f'nella tua provincia ({u["provincia"]})' if u.get("provincia") else "nella tua zona"
    g.PAGINA.clear()      # 30/12/2026: email corta. Le sezioni lunghe sono una riga con la freccia e stanno nella pagina di oggi (g.apribile)
    P = [f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-radius:28px;background:#dbe9ff;background-image:linear-gradient(135deg,#cfe6ff 0%,#eef3ff 45%,#f3ecff 100%)"><tr><td style="padding:26px 24px 20px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td style="font-size:16px;font-weight:650;color:{g.INK}">{g.LOGO_EMAIL}GaraPronta</td><td align="right" style="font-size:12px;color:{g.INK2}">{gg.day} {mesi[gg.month - 1]}</td></tr></table>
<div style="font-size:40px;font-weight:700;letter-spacing:-.045em;line-height:1.02;color:{g.INK};margin:26px 0 8px">{n} {"occasione" if n == 1 else "occasioni"}<br><span style="color:{g.INK3}">{"nuova" if n == 1 else "nuove"} per te.</span></div>
<div style="font-size:13px;color:{g.INK2};margin-bottom:18px">{e(prof or u["settore"])} · {e(u["regione"])}{(" (" + e(u["provincia"]) + ")") if prof and u.get("provincia") else ""}{(" · " + e(", ".join(u["specialita"]))) if u.get("specialita") else ""}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{_tile(len(i), "invito a cui candidarti" if len(i) == 1 else "inviti a cui candidarti", g.BLU) if i else ""}{_tile(len(b), "gara nuova" if len(b) == 1 else "gare nuove") if b else ""}{_tile(len(vic), f"incarichi adatti a te dati in {vic_gg} giorni") if prof else _tile(len(sel["diretti"]), "incarichi dati senza gara" if tec else "contratti dati senza gara")}</tr></table></td></tr></table>"""]
    if i:
        P.append(g.titolo_sezione("Fatti invitare", f"Cercano {chi} come te", "Candidati entro la scadenza per essere invitato.") + "".join(_scheda(a, it, s, "indagine", k, v, prof, True) for a, it, s, k, v in i[:8]))
    if b:
        P.append(g.titolo_sezione("Gare nuove", "Uscite ieri nella tua zona", "Ordinate per importo.") + "".join(_scheda(a, it, s, "bando", k, v, prof, True) for a, it, s, k, v in b[:10]))
    if vic:      # la parte che serve di più a un singolo professionista: chi dà incarichi come i suoi, vicino a lui
        val = sorted(x[2]["valore"] for x in vic)
        r = ""
        for v in vic_enti[:3]:
            a0, st = v[0][1], TT.sito(v[0][1])
            es = " · ".join(f'{g.euro(it["valore"])}' for _, _, it in v[:3])
            r += _riga(f'<b style="color:{g.BLU}">{len(v)} {"incarico" if len(v) == 1 else "incarichi"}</b> · gli ultimi: {es}', g.ente_bello(a0.get("ente") or ""),
                       "Ultimo: " + e(g._breve(titolo_di(v[0][1], v[0][2]), 130)) + (f' · <a href="{e(st)}" style="color:{g.BLU};font-weight:600;text-decoration:none">sito dell\'ente ›</a>' if st else ""))
        P.append(g.titolo_sezione("Vicino a te", "Chi dà incarichi come i tuoi", f'{len(vic)} incarichi adatti a {"uno studio" if prof.startswith("Studio") else "un " + prof.lower()} dati senza gara negli ultimi {vic_gg} giorni, {e(dove)}. '
                                  f'Metà vale meno di {g.euro(val[len(val) // 2])}. Presentati a questi enti e iscriviti ai loro elenchi: chi non è conosciuto non viene chiamato.') + _TAB.format(r, ""))
        r = "".join(_riga(f'{e(g.ente_bello(a.get("ente") or ""))} · {gg_it(gi)}', g._breve(titolo_di(a, it), 150), f'<b>{g.euro(it["valore"])}</b> · affidato a {e(g.pubblico(g.imprese(it)[0]) if g.imprese(it) else "")}') for gi, a, it, _ in vic[:6])
        g.apribile("incarichi", g.titolo_sezione("Vicino a te", "Gli ultimi incarichi di questo tipo", "Che lavori sono, quanto valgono e a chi sono andati.") + _TAB.format(r, f'<div style="font-size:12px;color:{g.INK3};padding-top:10px">Scelti dal titolo in base alla professione. Il ribasso e i requisiti sono nell\'affidamento dell\'ente.</div>'))
    try:   # gare uscite in Gazzetta europea e non ancora su ANAC
        import europa as _EU
        P.append(_EU.blocco(u, giorno))
    except Exception as ex:
        print("  Gazzetta europea non inserita:", repr(ex)[:200])
    try:   # avvisi piccoli ed elenchi letti sui siti e sulle piattaforme degli enti
        import enti_avvisi as _EA
        if len(_EA.per_utente(u)) > 3:
            g.apribile("avvisi", _EA.blocco(u, 40), False)
        P.append(re.sub(r">e altri (\d+)\.</div>", lambda m: f'><a href="{g.url_oggi(u)}#avvisi" style="color:{g.BLU};font-size:13px;font-weight:600;text-decoration:none">e altri {m.group(1)} ›</a></div>', _EA.blocco(u, 3)))
        g.apribile("albi", _EA.blocco_albi(u))
    except Exception as ex:
        print("  avvisi degli enti non inseriti:", repr(ex)[:200])
    if el:
        P.append(g.titolo_sezione("Elenchi aperti", "Iscriviti e fatti chiamare", f"Enti che stanno raccogliendo {chi} da invitare: chi non è in elenco non viene chiamato.") +
                 _TAB.format("".join(_riga(e(a.get("ente") or ""), g._breve(titolo_di(a, it), 160), f'<a href="{e(a.get("link") or g.SITE)}" style="color:{g.BLU};font-weight:600;text-decoration:none">Come iscriversi →</a>') for a, it, s in el[:6]), ""))
    cp = sel.get("partner") or []
    if cp:
        P.append(g.titolo_sezione("Cercano proprio te", "Gare edili dove serve un impiantista", "La categoria principale è edile, ma la gara chiede anche i tuoi impianti: chi partecipa ha bisogno di un partner o di un subappaltatore qualificato.") +
                 _TAB.format("".join(_riga(f'{e(a.get("ente") or "")} · {importo(it.get("valore"))}', g._breve(titolo_di(a, it), 160), f'Serve anche <b style="color:{g.BLU}">{e(", ".join(c.replace(" ", "") for c in it["cat"] if S.SOA_IMPIANTI.get(c) is not None))}</b>', g.url_scheda(it)) for a, it, s, k, v in gruppi(cp)[:6]), ""))
    gia = {it.get("cig") for _, it, _ in sel["bandi"] + sel["indagini"]}
    ap = sorted(gruppi([(a, it, s) for _, a, it, s in aperte if it.get("cig") not in gia]), key=lambda x: str(g.scad_di(x[1], x[0]) or "9999"))
    lette = [x for x in ap if PL.reso(x[1].get("cig")).get("lavori")]      # aperte e già lette per intero: si mostra che cosa c'è scritto dentro, non solo il titolo
    if prof and u.get("provincia"):      # prima quelle nella provincia dell'iscritto, poi per scadenza
        lette.sort(key=lambda x: TT.provincia(x[0], x[1]) != TT._kp(u["provincia"]))
    if lette:
        P.append(g.titolo_sezione("Lette per te", "Cosa c'è scritto dentro", "Gare ancora aperte di cui abbiamo letto per intero i documenti di gara.") +
                 "".join(_scheda(a, it, s, "bando", k, v, prof, True) for a, it, s, k, v in lette[:2]))
        if len(lette) > 2:      # le altre, con il sunto e l'analisi per esteso, nella pagina di oggi
            g.apribile("lette", g.titolo_sezione("Lette per te", f"Gare aperte lette per intero: {len(lette[:8])}", "Che cosa chiedono, compenso, requisiti e scadenze, dai documenti di gara.") +
                       "".join(_scheda(a, it, s, "bando", k, v, prof) for a, it, s, k, v in lette[:8]))      # le prime due per esteso, le altre in breve: il resto è nella scheda
        ap = [x for x in ap if x not in lette[:8]]
    if ap:
        r = ""
        for a, it, s, k, v in ap[:60]:
            d, q = g.giorni_a(g.scad_di(it, a) or "")
            quando = f'<b style="color:#c2410c">scade {"oggi" if q == 0 else "domani" if q == 1 else f"il {d:%d/%m} · {q} gg"}</b>' if d else "scadenza non indicata"
            r += _riga(f'{e(a.get("ente") or "")} · {importo(v)}{f" in {k} lotti" if k > 1 else ""} · {quando}', g._breve(titolo_di(a, it), 160), e(" · ".join(s)) + (lambda c: f'<br><b style="color:{TT.NOMI[c[0]][1]}">{(TT.NOMI[c[0]][0] if c[2] else "Di solito serve una squadra")}</b> · {e(c[1])}' if c[0] else "")(TT.chi_puo(prof, a, it, PL.reso(it.get("cig")))), g.url_scheda(it))
        g.apribile("aperte", g.titolo_sezione("Le tue gare", f"Ancora aperte: {len(ap)}", "Uscite nei giorni scorsi, in ordine di scadenza.") +
                 _TAB.format(r, f'<div style="font-size:12px;color:{g.INK3};padding-top:10px">e altre {len(ap) - 60}.</div>' if len(ap) > 60 else ""))
    if tec:
        L, tot = senza_progetto(u)
        if L:
            import arrivo as A
            r = "".join(_riga(f'{e(A.ente_bello(x["ente"]))}{(" · " + e(", ".join(A.titolo(c) for c in x.get("comuni") or [])[:60])) if x.get("comuni") else ""}', g._breve(A.titolo(x["t"].split(" · ")[0]), 160),
                              f'Opera da <b>{A.euro(x["costo"])}</b> · finanziamento registrato a {A.mese_it(x["gen"])}') for x in L)
            g.apribile("prima", g.titolo_sezione("Prima della gara", "Opere finanziate senza un incarico di progettazione",
                                      f"Per queste opere ANAC non registra ancora né il progettista né la gara ({tot} nella tua zona): è il momento di farsi conoscere dall'ente. L'ente può anche progettare con i suoi uffici.") + _TAB.format(r, ""))
    else:
        L, tot = in_scadenza(u)
        if L:
            r = "".join(_riga(f'{e(x["ente"] or "")} · {g.euro(x["v"])} · <b style="color:#c2410c">finisce il {gg_it(x["fine"])[:5]}</b>', g._breve(g.pulito(x["t"]), 160),
                              f'Oggi ce l\'ha <b>{e(g.pubblico(x["chi"][0]))}</b> · {e(" · ".join(x["sp"]))}') for x in L)
            g.apribile("prima", g.titolo_sezione("Prima della gara", "Manutenzioni che stanno per finire",
                                      f"Contratti con la fine scritta dall'ente e nessun nuovo affidamento su ANAC ({tot} nella tua zona). Scrivi adesso all'ufficio tecnico: con la rotazione, di norma l'ente non può riaffidare subito alla stessa impresa.") + _TAB.format(r, ""))
    d = sel["diretti"]
    if d:
        r = "".join(_riga(e(a.get("ente") or "") + (" · " + e(", ".join(S.regioni_di(a, it)[:2]))), g._breve(titolo_di(a, it), 150), f'<b style="color:{g.BLU}">{e(", ".join(g.imprese(it))[:90])}</b> · {g.euro(it.get("valore"))}') for a, it, s in d[:20])
        g.apribile("diretti", g.titolo_sezione("Senza gara", "Chi ha preso cosa ieri", f'{len(d)} affidamenti diretti nella tua zona, per {g.euro(sum(it.get("valore") or 0 for _, it, _ in d))}. Ecco i più grandi.') + _TAB.format(r, ""), False)
    if sel["esiti"]:
        r = "".join(_riga(e(a.get("ente") or ""), g._breve(titolo_di(a, it), 150), f'<b style="color:{g.BLU}">🏆 {e(", ".join(g.imprese(it))[:90])}</b> · {g.euro(it.get("valore"))}' +
                          (f' · ribasso <b>{g.virgola(g.ribasso(it))}%</b>' if g.ribasso(it) is not None else "")) for a, it, s in sel["esiti"][:30])
        g.apribile("esiti", g.titolo_sezione("Esiti", "Chi ha vinto ieri", "Importo e ribasso dai dati ANAC.") + _TAB.format(r, ""))
    en = enti_attivi(u)
    if en:
        mx = en[0]["m"]
        r = "".join(f'<tr><td style="font-size:13px;color:{g.INK};padding:8px 0;width:58%">{e(x["nome"] or "")}<div style="font-size:11px;color:{g.INK3}">{x["diversi"]} {"professionisti e studi diversi" if tec else "imprese diverse"} · {g.euro(x["val"])}</div></td>'
                    f'<td style="padding:8px 10px"><div style="height:8px;background:#ececf0;border-radius:99px"><div style="height:8px;width:{max(8, round(x["m"] / mx * 100))}%;background:{g.BLU};border-radius:99px"></div></div></td>'
                    f'<td align="right" style="font-size:13px;font-weight:700;color:{g.INK}">{x["m"]}</td></tr>' for x in en)
        g.apribile("attivi", g.titolo_sezione("Da chi farsi conoscere", "Gli enti che affidano di più", f'{"Incarichi tecnici" if tec else "Contratti di impianti e manutenzioni"} affidati negli ultimi 12 mesi nella tua zona.') + _TAB.format(r, ""))
    P.append(g.righe_apribili(u))
    if not (b or i or el):
        P.insert(1, f'<div style="background:#fff;border-radius:22px;border:1px solid #ececf0;padding:18px 22px;margin-top:20px;font-size:14px;color:{g.INK}">Ieri nessuna gara nuova per te nella tua zona. Qui sotto trovi quelle ancora aperte e le occasioni prima della gara.</div>')
    corpo = f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"></head>
<body style="margin:0;padding:0;background:#f5f5f7;font-family:{g.FONT};color:{g.INK};overflow-wrap:anywhere;word-break:break-word">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f5f5f7"><tr><td align="center" style="padding:20px 12px 40px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px"><tr><td>
{''.join(P)}
<div style="font-size:11px;color:{g.INK3};margin-top:26px;line-height:1.55;text-align:center">Fonte: Piattaforma di pubblicità legale ANAC (CC BY 4.0){" e OpenCUP" if tec else ""}. Controlla sempre i requisiti sui documenti ufficiali.<br>
Ricevi questa email perché ti sei iscritto a GaraPronta · <a href="mailto:garapronta@gmail.com?subject=Disiscrivimi" style="color:{g.INK3}">Disiscriviti</a> · <a href="{g.SITE}privacy.html" style="color:{g.INK3}">Privacy</a></div>
</td></tr></table></td></tr></table></body></html>"""
    try:
        g.scrivi_pagina_oggi(u, giorno)
    except Exception as ex:
        print("  pagina di oggi non scritta:", repr(ex)[:200])
    return corpo, n
