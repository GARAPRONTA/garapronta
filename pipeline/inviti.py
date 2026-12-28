"""Gare a inviti in corso (piattaforme degli enti) e lavori nei programmi triennali (MIT): pagine web e blocchi email.

Dati: indici/inviti_corso.json (tools/inviti_live.py, ogni mattina) e indici/programmi/<regione>.json.gz
(tools/programmi_build.py, ogni lunedì). Nessuna stima: sono elenchi pubblicati dagli enti."""
import glob
import gzip
import html
import json
import math
import os
import re
import unicodedata
from datetime import date, datetime

SITE = "https://garapronta.github.io/garapronta/"
LOGO = '<svg viewBox="8 8 48 48" width="18" height="18" aria-hidden="true" style="vertical-align:-3px;margin-right:7px"><path d="M46.14 17.86A20 20 0 1 0 52 32" fill="none" stroke="currentColor" stroke-width="8"/><circle cx="32" cy="32" r="8" fill="#007aff"/></svg>'
ICONE = '<link rel="icon" href="https://garapronta.github.io/garapronta/logo/favicon.svg" type="image/svg+xml"><link rel="icon" href="https://garapronta.github.io/garapronta/logo/favicon-32.png" sizes="32x32"><link rel="apple-touch-icon" href="https://garapronta.github.io/garapronta/logo/apple-touch-icon.png">'
_D = {}
QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.join(QUI, "..")
e = html.escape


def _norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]+", " ", s).strip()


def _comuni_regioni():
    if "cr" not in _D:
        _D["cr"] = json.load(open(os.path.join(QUI, "comuni_regioni.json")))
    return _D["cr"]


def _prov_da_codice():
    """Codice ISTAT di provincia (3 cifre) -> sigla, ricavato dai baricentri: comuni con lo stesso prefisso -> provincia più vicina."""
    if "pc" not in _D:
        c = json.load(open(os.path.join(RADICE, "indici", "comuni_coord.json")))
        sig = {k: v for k, v in c["province"].items() if re.fullmatch(r"[A-Z]{2}", k)}
        acc = {}
        for cod, (la, lo) in c["comuni"].items():
            a = acc.setdefault(cod[:3], [0, 0, 0])
            a[0] += la; a[1] += lo; a[2] += 1
        _D["pc"] = {p: min(sig, key=lambda s: (sig[s][0] - a[0] / a[2]) ** 2 + ((sig[s][1] - a[1] / a[2]) * math.cos(math.radians(a[0] / a[2]))) ** 2)
                    for p, a in acc.items()}
    return _D["pc"]


def num(n):
    return f"{n:,}".replace(",", ".")


def euro(v):
    if not v:
        return "—"
    if v >= 1e9:
        return f"{v / 1e9:.2f} miliardi €".replace(".", ",")
    if v >= 1e6:
        return f"{v / 1e6:.2f} mln €".replace(".", ",")
    return f"{round(v):,} €".replace(",", ".")


def _imp(s):
    try:
        return float(str(s).replace(".", "").replace(",", "."))
    except ValueError:
        return None


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()).strip("-")


# ---------------------------------------------------------------- gare a inviti in corso

def inviti():
    if "inv" not in _D:
        p = os.path.join(RADICE, "indici", "inviti_corso.json")
        d = json.load(open(p)) if os.path.exists(p) else {"gare": []}
        cr = _comuni_regioni()
        for g in d["gare"]:
            n = _norm(re.sub(r"(?i)^(comune|citt[aà]|unione dei comuni|unione) (di |del |della |dei )?", "", g.get("ente") or ""))
            g["regione"] = cr.get(n) or g.get("regione_host")
            g["imp"] = _imp(g.get("importo"))
        _D["inv"] = d
    return _D["inv"]


def _scad(g):
    try:
        return datetime.strptime((g.get("scadenza") or "")[:10], "%d/%m/%Y").date()
    except ValueError:
        return None


def _pub(g):
    try:
        return datetime.strptime((g.get("pubblicata") or "")[:10], "%d/%m/%Y").date()
    except ValueError:
        return date.min


def in_corso(g):
    s = _scad(g)
    return (g.get("stato") or "").lower().startswith("pubblicat") and (not s or s >= date.today())


def stato_txt(g):
    if g.get("fase") == "Indagine":
        return "indagine di mercato: l'ente cerca imprese da invitare" + (" (aperta)" if in_corso(g) else "")
    return "gara a inviti in corso" if in_corso(g) else f"gara a inviti, offerte chiuse ({(g.get('stato') or '').lower()})"


def per_regioni(regs, fasi=("Gara",)):
    regs = {_norm(r) for r in regs}
    out = [g for g in inviti()["gare"] if (not regs or _norm(g.get("regione") or "") in regs) and g.get("fase") in fasi]
    return sorted(out, key=lambda g: (in_corso(g), _pub(g)), reverse=True)


SPIEGA_INVITI = ("Sono procedure negoziate senza bando: partecipano solo le imprese che l'ente ha invitato, scelte dai suoi elenchi "
                 "o da un'indagine di mercato. Sul portale ANAC non ci sono: la legge (art. 50, comma 2-bis, del codice) chiede all'ente "
                 "di pubblicarne l'avvio sul proprio sito, e noi le leggiamo dalle piattaforme degli enti. Se non sei stato invitato, "
                 "iscriviti all'elenco e alla piattaforma di quell'ente: è lì che sceglie chi invitare la prossima volta.")


def blocco_email_inviti(u, INK="#1d1d1f", INK2="#6e6e73", INK3="#86868b", BLU="#007aff", max_n=6):
    regs = [x.strip() for x in re.split(r"[,;/]+", u.get("regione") or "") if x.strip() and x.strip().lower() != "tutta italia"]
    sel = per_regioni(regs)
    if not sel:
        return ""
    righe = "".join(f"""<tr><td style="padding:12px 0;border-top:1px solid #f0f0f3">
<div style="font-size:12px;color:{INK3}">{e(g.get('ente') or '')} · {e(g.get('regione') or '')}</div>
<div style="font-size:14px;color:{INK};margin:3px 0">{e((g.get('titolo') or '')[:160])}</div>
<div style="font-size:12px;color:{INK2}">{euro(g.get('imp'))} · {e(stato_txt(g))} · offerte entro {e(g.get('scadenza') or '—')} · <a href="{e(g['link'])}" style="color:{BLU};text-decoration:none;font-weight:600">piattaforma dell'ente ›</a></div></td></tr>""" for g in sel[:max_n])
    reg0 = slug(regs[0]) if regs else ""
    return f"""<div style="margin:34px 0 14px"><div style="font-size:13px;font-weight:600;color:{BLU};margin-bottom:4px">Gare a inviti</div>
<div style="font-size:24px;font-weight:700;letter-spacing:-.03em;color:{INK}">Chi sta invitando imprese nella tua zona</div>
<div style="font-size:14px;color:{INK2};margin-top:4px">{len(sel)} gare a inviti di lavori negli ultimi 60 giorni, {sum(1 for g in sel if in_corso(g))} ancora aperte. {e(SPIEGA_INVITI)}</div></div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:4px 22px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{righe}</table>
<div style="padding-top:10px"><a href="{SITE}g/inviti/{reg0 + '.html' if reg0 else ''}" style="color:{BLU};font-size:14px;font-weight:600;text-decoration:none">Tutte le gare a inviti della tua regione →</a></div></td></tr></table>"""


# ---------------------------------------------------------------- programmi triennali

def programmi():
    if "prog" not in _D:
        R = {}
        for f in glob.glob(os.path.join(RADICE, "indici", "programmi_v2", "*.json.gz")):
            d = json.load(gzip.open(f, "rt"))
            R[d["regione"]] = d
        _D["prog"] = R
    return _D["prog"]


MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]


def quando(x):
    m = x.get("mese")
    try:
        return f"{MESI[int(m) - 1]} {x['anno']}"
    except (TypeError, ValueError, IndexError):
        return str(x["anno"])


def interventi(reg, anno_min=None, imp_min=150000):
    anno_min = anno_min or date.today().year
    d = programmi().get(reg)
    if not d:
        return []
    pc = _prov_da_codice()
    out = []
    for en in d["enti"]:
        for i in en["interventi"]:
            if (i.get("imp") or 0) < imp_min or (i.get("anno") or 0) < anno_min:
                continue
            ist = str(i.get("istat") or "")
            out.append({**i, "ente": en["ente"], "cf": en.get("cf"), "atto": en.get("atto"), "prog": en.get("titolo"),
                        "prov": pc.get(ist[3:6]) if len(ist) >= 6 else None})
    return sorted(out, key=lambda x: (x["anno"], -(x.get("imp") or 0)))


def blocco_email_programmi(u, INK="#1d1d1f", INK2="#6e6e73", INK3="#86868b", BLU="#007aff", max_n=5):
    regs = [x.strip() for x in re.split(r"[,;/]+", u.get("regione") or "") if x.strip() and x.strip().lower() != "tutta italia"]
    anno = date.today().year + (1 if date.today().month >= 11 else 0)    # a fine anno conta l'elenco annuale dell'anno dopo
    sel = []
    for r in regs:
        nome = next((k for k in programmi() if _norm(k) == _norm(r)), None)
        if nome:
            sel += [(nome, x) for x in interventi(nome, anno) if x["anno"] == anno and x.get("liv") in ("progetto esecutivo", "progetto di fattibilità tecnico-economica")]
    if not sel:
        return ""
    sel.sort(key=lambda t: -(t[1].get("imp") or 0))
    righe = "".join(f"""<tr><td style="padding:12px 0;border-top:1px solid #f0f0f3">
<div style="font-size:12px;color:{INK3}">{e(x['ente'][:90])}{(' · ' + e(x['prov'])) if x.get('prov') else ''}</div>
<div style="font-size:14px;color:{INK};margin:3px 0">{e(x['d'][:160])}</div>
<div style="font-size:12px;color:{INK2}">{euro(x.get('imp'))} · avvio della gara previsto: <b>{e(quando(x))}</b> · {e(x.get('liv') or '')}</div></td></tr>""" for _, x in sel[:max_n])
    return f"""<div style="margin:34px 0 14px"><div style="font-size:13px;font-weight:600;color:{BLU};margin-bottom:4px">Programmi triennali</div>
<div style="font-size:24px;font-weight:700;letter-spacing:-.03em;color:{INK}">I lavori che gli enti faranno nel {anno}</div>
<div style="font-size:14px;color:{INK2};margin-top:4px">Dall'elenco annuale dei programmi triennali (art. 37 del codice), solo quelli con progetto già pronto o quasi: {len(sel)} nella tua zona. Sono i lavori che andranno a gara, spesso con inviti: iscriviti adesso agli elenchi di questi enti.</div></div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:4px 22px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{righe}</table>
<div style="padding-top:10px"><a href="{SITE}g/programmi/{slug(sel[0][0])}.html" style="color:{BLU};font-size:14px;font-weight:600;text-decoration:none">Tutti i lavori in programma →</a></div></td></tr></table>"""


# ---------------------------------------------------------------- pagine

CSS = """body{margin:0;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#1d1d1f;background:#f5f5f7;line-height:1.5}
.w{max-width:1080px;margin:0 auto;padding:0 18px 50px} header{padding:22px 0} header a{font-weight:650;color:#1d1d1f;text-decoration:none}
.card{background:#fff;border:1px solid #e5e5ea;border-radius:26px;padding:26px;margin-bottom:16px;overflow-x:auto} h1{font-size:32px;letter-spacing:-.03em;line-height:1.12;margin:0 0 10px}
p{color:#3a3a3c;margin:0 0 8px} table{width:100%;border-collapse:collapse;min-width:760px}
th{text-align:left;font-size:12px;color:#86868b;font-weight:500;padding:8px 10px 8px 0} td{font-size:14px;padding:12px 10px 12px 0;border-top:1px solid #f0f0f3;vertical-align:top}
small{display:block;color:#86868b;font-size:12px} a{color:#007aff;font-weight:600;text-decoration:none} .f{font-size:12px;color:#86868b;text-align:center}
.k{display:inline-block;background:#f5f5f7;border-radius:18px;padding:14px 18px;margin:6px 10px 6px 0;min-width:150px} .k b{display:block;font-size:26px;letter-spacing:-.03em}
select{font:inherit;padding:8px 12px;border:1px solid #d2d2d7;border-radius:10px;margin:0 8px 8px 0;background:#fff}"""
FILTRO = """<script>function gpF(){var p=document.getElementById('fp').value,a=document.getElementById('fa')?document.getElementById('fa').value:'',n=0;
document.querySelectorAll('tr[data-p]').forEach(function(r){var ok=(!p||r.dataset.p===p)&&(!a||r.dataset.a===a);r.style.display=ok?'':'none';if(ok)n++;});document.getElementById('nv').textContent=n;}</script>"""


def _pagina(tit, corpo, fonte):
    return f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">{ICONE}<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(tit)} · GaraPronta</title><link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,400..700&display=swap" rel="stylesheet"><style>{CSS}</style></head>
<body><div class="w"><header><a href="{SITE}">{LOGO}GaraPronta</a> · <a href="{SITE}g/inviti/" style="font-weight:500">Gare a inviti</a> · <a href="{SITE}g/programmi/" style="font-weight:500">Lavori in programma</a> · <a href="{SITE}g/arrivo/" style="font-weight:500">Lavori in arrivo</a></header>
{corpo}<p class="f">{fonte} · <a href="{SITE}privacy.html" style="color:#86868b;font-weight:400">Privacy</a></p></div></body></html>"""


def scrivi_pagine():
    n = 0
    os.makedirs("g/inviti", exist_ok=True)
    os.makedirs("g/programmi", exist_ok=True)
    d = inviti()
    gare = sorted(d["gare"], key=lambda g: (in_corso(g), _pub(g)), reverse=True)
    fonte_i = (f"Fonte: elenchi pubblici delle piattaforme telematiche degli enti (procedure negoziate di lavori pubblicate negli ultimi 60 giorni), letti il "
               f"{e((d.get('aggiornato') or '')[:10])} da {d.get('host_letti', 0)} piattaforme. Per partecipare serve l'invito dell'ente.")
    per_reg = {}
    for g in gare:
        per_reg.setdefault(g.get("regione") or "Altre", []).append(g)
    righe_r = ""
    for reg, L in sorted(per_reg.items(), key=lambda kv: -len(kv[1])):
        righe = "".join(f'<tr data-p="{e(g.get("fase") or "")}" data-a=""><td><b>{e((g.get("titolo") or "")[:220])}</b><small>{e(g.get("ente") or "")}</small></td>'
                        f'<td style="text-align:right;white-space:nowrap"><b>{euro(g.get("imp"))}</b></td>'
                        f'<td>{e(stato_txt(g))}<small>pubblicata il {e(g.get("pubblicata") or "")}</small></td>'
                        f'<td style="white-space:nowrap">{e(g.get("scadenza") or "—")}<small>vista da noi il {e(g.get("visto_dal") or "")}</small></td>'
                        f'<td><a href="{e(g["link"])}">Piattaforma</a>{("<small>CIG " + e(g["cig"]) + "</small>") if g.get("cig") else ""}</td></tr>' for g in L)
        corpo = (f'<div class="card"><h1>Gare a inviti in {e(reg)}, ultimi 60 giorni</h1><p>{e(SPIEGA_INVITI)}</p>'
                 f'<p><select id="fp" onchange="gpF()"><option value="">Tutte</option><option value="Gara">Gare a inviti</option>'
                 f'<option value="Indagine">Indagini di mercato</option></select><span style="color:#86868b;font-size:13px"><span id="nv">{len(L)}</span> mostrate</span></p></div>'
                 f'<div class="card"><table><tr><th>Lavoro</th><th style="text-align:right">Importo</th><th>Fase</th><th>Scadenza</th><th></th></tr>{righe}</table></div>' + FILTRO)
        open(f"g/inviti/{slug(reg)}.html", "w").write(_pagina(f"Gare a inviti in {reg}", corpo, fonte_i))
        n += 1
        righe_r += f'<tr><td><a href="{slug(reg)}.html">{e(reg)}</a></td><td style="text-align:right">{sum(1 for g in L if g.get("fase") == "Gara")}</td><td style="text-align:right">{sum(1 for g in L if g.get("fase") == "Indagine")}</td><td style="text-align:right">{euro(sum(g.get("imp") or 0 for g in L))}</td></tr>'
    corpo = (f'<div class="card"><h1>Gare a inviti degli ultimi 60 giorni</h1><p>{e(SPIEGA_INVITI)}</p><div><span class="k"><b>{num(sum(1 for g in gare if g.get("fase") == "Gara"))}</b>gare a inviti</span><span class="k"><b>{num(sum(1 for g in gare if g.get("fase") == "Gara" and in_corso(g)))}</b>ancora aperte</span>'
             f'<span class="k"><b>{num(sum(1 for g in gare if g.get("fase") == "Indagine"))}</b>indagini di mercato</span></div></div>'
             f'<div class="card"><table style="min-width:480px"><tr><th>Regione</th><th style="text-align:right">Gare a inviti</th><th style="text-align:right">Indagini</th><th style="text-align:right">Valore</th></tr>{righe_r}</table></div>')
    open("g/inviti/index.html", "w").write(_pagina("Gare a inviti", corpo, fonte_i))
    n += 1
    # programmi triennali
    P = programmi()
    righe_r = ""
    anno0 = date.today().year
    for reg in sorted(P):
        L = interventi(reg, anno0)
        if not L:
            continue
        prov = sorted({x["prov"] for x in L if x.get("prov")})
        anni = sorted({x["anno"] for x in L})
        top = L[:1500]
        righe = "".join(f'<tr data-p="{e(x.get("prov") or "")}" data-a="{x["anno"]}"><td><b>{e(x["d"][:240])}</b><small>{e(x["ente"][:120])}{(" (" + e(x["prov"]) + ")") if x.get("prov") else ""}</small></td>'
                        f'<td style="text-align:right;white-space:nowrap"><b>{euro(x.get("imp"))}</b></td><td style="text-align:center"><b>{e(quando(x))}</b><small>avvio gara previsto</small></td>'
                        f'<td>{e(x.get("liv") or "—")}</td><td>{("CUP " + e(x["cup"])) if x.get("cup") else ""}<small>CUI {e(x.get("cui") or "")}</small>'
                        f'{("<a href=" + chr(34) + e(x["atto"]) + chr(34) + ">atto</a>") if x.get("atto") else ""}</td></tr>' for x in top)
        corpo = (f'<div class="card"><h1>Lavori in programma in {e(reg)}</h1><p>{num(len(L))} lavori da 150.000 € in su che gli enti hanno messo nei '
                 f'programmi triennali ({euro(sum(x.get("imp") or 0 for x in L))}), dal {anno0} in poi. Il programma triennale (art. 37 del codice) è la lista dei lavori '
                 f'che ogni ente conta di fare, anno per anno: quelli con il progetto esecutivo o di fattibilità già pronto sono i più vicini alla gara.</p>'
                 f'<p><select id="fp" onchange="gpF()"><option value="">Tutte le province</option>' + "".join(f"<option>{e(p)}</option>" for p in prov) + '</select>'
                 f'<select id="fa" onchange="gpF()"><option value="">Tutti gli anni</option>' + "".join(f"<option>{a}</option>" for a in anni) + '</select>'
                 f'<span style="color:#86868b;font-size:13px"><span id="nv">{len(top)}</span> mostrati</span></p></div>'
                 f'<div class="card"><table><tr><th>Lavoro</th><th style="text-align:right">Importo</th><th style="text-align:center">Anno</th><th>Progetto</th><th></th></tr>{righe}</table></div>' + FILTRO)
        open(f"g/programmi/{slug(reg)}.html", "w").write(_pagina(f"Lavori in programma in {reg}", corpo,
             f"Fonte: Ministero delle infrastrutture e dei trasporti, Servizio Contratti Pubblici, programmi triennali pubblicati dagli enti (aggiornati al {e(P[reg].get('aggiornato') or '')}). Provincia ricavata dal codice ISTAT del luogo dei lavori."))
        n += 1
        righe_r += f'<tr><td><a href="{slug(reg)}.html">{e(reg)}</a></td><td style="text-align:right">{num(len(L))}</td><td style="text-align:right">{euro(sum(x.get("imp") or 0 for x in L))}</td></tr>'
    if righe_r:
        corpo = (f'<div class="card"><h1>Lavori in programma</h1><p>I lavori che gli enti pubblici hanno messo nei loro programmi triennali: sapere prima '
                 f'quali lavori arriveranno, e quando, ti dà il tempo di iscriverti agli elenchi degli enti ed essere tra gli invitati.</p></div>'
                 f'<div class="card"><table style="min-width:420px"><tr><th>Regione</th><th style="text-align:right">Lavori</th><th style="text-align:right">Valore</th></tr>{righe_r}</table></div>')
        open("g/programmi/index.html", "w").write(_pagina("Lavori in programma", corpo, "Fonte: MIT, Servizio Contratti Pubblici, programmi triennali (art. 37 D.Lgs. 36/2023)."))
        n += 1
    return n
