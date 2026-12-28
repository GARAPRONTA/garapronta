"""Lavori in arrivo: pagine web, blocco email del lunedì e avviso "te l'avevamo segnalato".

Dati: indici/arrivo/<regione>.json.gz e indici/arrivo_storico.json (tools/arrivo_build.py, ogni mese).
Un lavoro "in arrivo" è un lavoro pubblico finanziato (ha un CUP su OpenCUP, attivo, da 150.000 € in su, generato negli
ultimi 30 mesi) per cui l'ANAC non registra ancora nessuna gara di lavori. La probabilità che la gara esca entro 12 mesi
è misurata sui lavori degli anni precedenti, non stimata a occhio.
"""
import glob
import gzip
import html
import json
import os
import re
from datetime import date

SITE = "https://garapronta.github.io/garapronta/"
LOGO = '<svg viewBox="8 8 48 48" width="18" height="18" aria-hidden="true" style="vertical-align:-3px;margin-right:7px"><path d="M46.14 17.86A20 20 0 1 0 52 32" fill="none" stroke="currentColor" stroke-width="8"/><circle cx="32" cy="32" r="8" fill="#007aff"/></svg>'
ICONE = '<link rel="icon" href="https://garapronta.github.io/garapronta/logo/favicon.svg" type="image/svg+xml"><link rel="icon" href="https://garapronta.github.io/garapronta/logo/favicon-32.png" sizes="32x32"><link rel="apple-touch-icon" href="https://garapronta.github.io/garapronta/logo/apple-touch-icon.png">'
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]
_DATI = {}


def num(n):
    return f"{n:,}".replace(",", ".")


def euro(v):
    if v is None:
        return "—"
    if v >= 1e9:
        return f"{v / 1e9:.1f} miliardi €".replace(".", ",")
    if v >= 1e6:
        return f"{v / 1e6:.1f} milioni €".replace(".", ",").replace(",0 milioni", " milioni")
    return f"{round(v):,} €".replace(",", ".")


def mese_it(s):
    try:
        a, m = s[:7].split("-")
        return f"{MESI[int(m) - 1]} {a}"
    except Exception:
        return s or ""


def titolo(s):
    s = (s or "").strip()
    if s.isupper():
        s = s.lower()
        s = re.sub(r"\b(i|ii|iii|iv|v|vi|s\.p\.a|srl|spa|cup|pnrr|asl|ats|aou|anas|rfi)\b", lambda m: m.group(1).upper(), s)
        s = s[:1].upper() + s[1:]
    return s


def ente_bello(s):
    s = re.sub(r"\s+-\s+[A-Z' ]+\s+-\s*$", "", (s or "").strip())      # "COMUNE DI ORTUERI - NUORO -" -> "COMUNE DI ORTUERI"
    return " ".join(w.capitalize() if len(w) > 2 or i == 0 else w.lower() for i, w in enumerate(s.lower().split()))


def storico():
    if "storico" not in _DATI:
        p = "indici/arrivo_storico.json"
        _DATI["storico"] = json.load(open(p)) if os.path.exists(p) else {}
    return _DATI["storico"]


def regioni():
    if "reg" not in _DATI:
        _DATI["reg"] = {}
        for f in sorted(glob.glob("indici/arrivo/*.json.gz")):
            d = json.load(gzip.open(f, "rt"))
            _DATI["reg"][d["regione"]] = d
    return _DATI["reg"]


def visti():
    if "visti" not in _DATI:
        p = "indici/arrivo_visti.json.gz"
        _DATI["visti"] = json.load(gzip.open(p, "rt")) if os.path.exists(p) else {}
    return _DATI["visti"]


def segnalato(cups):
    """Per una gara appena uscita: da quando era tra i lavori in arrivo (mese 'AAAA-MM') o None."""
    v = visti()
    mesi = [v[c] for c in (cups or []) if c in v]
    return min(mesi) if mesi else None


def url_progetto(cup):
    m = storico().get("url_progetto")
    return m.format(cup=cup) if m else None


def slug(s):
    return re.sub(r"[^a-z]+", "-", (s or "").lower()).strip("-")


def _frase_storico():
    g = (storico().get("gruppi") or {}).get("tutti") or {}
    if not g.get("entro12"):
        return ""
    return (f"Dei lavori finanziati dal 2023, il <b>{g['entro12']}%</b> è andato in gara entro 12 mesi e il <b>{g.get('entro24') or '—'}%</b> "
            f"entro 24 mesi; quando la gara arriva, di solito arriva <b>{g.get("attesa_mesi")} mesi</b> dopo il finanziamento (mediana).")


def _riga(x, prov_nome=True):
    e = html.escape
    up = url_progetto(x["cup"])
    badge = []
    if x.get("prog"):
        badge.append(f'<span class="b g">progettazione già affidata ({e(mese_it(x["prog"]))})</span>')
    if x.get("cop"):
        badge.append(f'<span class="b">fondi {e(x["cop"].lower())}</span>')
    proc = ("affidamento con <b>procedura negoziata</b>: l'ente invita almeno 5 imprese" if x["costo"] < 1_000_000 else
            "procedura negoziata con almeno 10 imprese invitate o gara aperta" if x["costo"] < 5_404_000 else "gara europea")
    return (f'<tr data-cat="{e(x.get("cat") or "")}" data-prov="{e(",".join(x.get("prov") or []))}">'
            f'<td><b>{e(titolo(x["t"]))[:220]}</b><small>{e(ente_bello(x["ente"]))} · {e(", ".join(titolo(c) for c in x.get("comuni") or [])[:80])}'
            f'{(" (" + e(",".join(x.get("prov") or [])) + ")") if prov_nome and x.get("prov") else ""}</small>'
            f'<small>{e(titolo(x.get("tip") or ""))}{(" · " + e(titolo(x.get("catint") or ""))) if x.get("catint") else ""}</small>{"".join(badge)}</td>'
            f'<td style="text-align:right;white-space:nowrap"><b>{euro(x["costo"])}</b><small>{proc}</small></td>'
            f'<td style="text-align:center"><b>{e((x.get("cat") or "—").replace(" ", ""))}</b><small>probabile</small></td>'
            f'<td style="text-align:center"><b>{str(x["p12"]) + "%" if x.get("p12") is not None else "—"}</b><small>entro 12 mesi</small></td>'
            f'<td style="white-space:nowrap">{e(mese_it(x["gen"]))}<small>CUP {e(x["cup"])}</small>'
            f'{("<a href=" + chr(34) + e(up) + chr(34) + ">scheda OpenCUP</a>") if up else ""}</td></tr>')


CSS = """body{margin:0;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#1d1d1f;background:#f5f5f7;line-height:1.5}
.w{max-width:1080px;margin:0 auto;padding:0 18px 50px} header{padding:22px 0} header a{font-weight:650;color:#1d1d1f;text-decoration:none}
.card{background:#fff;border:1px solid #e5e5ea;border-radius:26px;padding:26px;margin-bottom:16px;overflow-x:auto} h1{font-size:32px;letter-spacing:-.03em;line-height:1.12;margin:0 0 10px}
h2{font-size:20px;letter-spacing:-.02em;margin:0 0 8px} p{color:#3a3a3c;margin:0 0 8px} table{width:100%;border-collapse:collapse;min-width:820px}
th{text-align:left;font-size:12px;color:#86868b;font-weight:500;padding:8px 10px 8px 0} td{font-size:14px;padding:12px 10px 12px 0;border-top:1px solid #f0f0f3;vertical-align:top}
small{display:block;color:#86868b;font-size:12px} a{color:#007aff;font-weight:600;text-decoration:none} .f{font-size:12px;color:#86868b;text-align:center}
.b{display:inline-block;font-size:11px;background:#f0f0f3;border-radius:99px;padding:2px 9px;margin:6px 6px 0 0;color:#3a3a3c} .b.g{background:#e9f8ef;color:#1f7a45}
.k{display:inline-block;background:#f5f5f7;border-radius:18px;padding:14px 18px;margin:6px 10px 6px 0;min-width:150px} .k b{display:block;font-size:26px;letter-spacing:-.03em}
select{font:inherit;padding:8px 12px;border:1px solid #d2d2d7;border-radius:10px;margin:0 8px 8px 0;background:#fff}"""

FILTRO_JS = """<script>
function gpFiltra(){var c=document.getElementById('fc').value,p=document.getElementById('fp')?document.getElementById('fp').value:'',n=0;
document.querySelectorAll('tr[data-cat]').forEach(function(r){var ok=(!c||r.dataset.cat===c)&&(!p||(','+r.dataset.prov+',').indexOf(','+p+',')>=0);
r.style.display=ok?'':'none';if(ok)n++;});document.getElementById('nv').textContent=n;}
(function(){var q=new URLSearchParams(location.search).get('cat');if(q){var s=document.getElementById('fc');s.value=q.replace(/([A-Z]+)(\\d)/,'$1 $2');gpFiltra();}})();
</script>"""


def _pagina(titolo_p, corpo):
    return f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">{ICONE}<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(titolo_p)} · GaraPronta</title>
<meta name="description" content="Lavori pubblici già finanziati che non sono ancora andati in gara: dove, quanto valgono e quanto è probabile che la gara esca nei prossimi 12 mesi.">
<link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,400..700&display=swap" rel="stylesheet"><style>{CSS}</style></head><body><div class="w">
<header><a href="{SITE}">{LOGO}GaraPronta</a> · <a href="{SITE}g/arrivo/" style="font-weight:500">Lavori in arrivo</a></header>
{corpo}
<p class="f">Fonti: OpenCUP – Dipartimento per la programmazione e il coordinamento della politica economica (CC-BY), dati al {html.escape(storico().get('opencup_al') or '')};
Banca dati nazionale dei contratti pubblici – ANAC (CC BY-SA 4.0), gare fino al {html.escape(storico().get('cig_fino_al') or '')}. Categoria SOA dedotta dalla classificazione del CUP: è un'indicazione, la categoria vera la decide il progetto.
· <a href="{SITE}privacy.html" style="color:#86868b;font-weight:400">Privacy</a></p></div></body></html>"""


def _come_funziona():
    g = storico().get("gruppi") or {}
    righe = "".join(f"<tr><td>{html.escape(k[0].upper() + k[1:])}</td><td style='text-align:right'>{num(v['n'])}</td>"
                    f"<td style='text-align:right'>{v.get('entro6') or '—'}%</td><td style='text-align:right'><b>{v.get('entro12') or '—'}%</b></td>"
                    f"<td style='text-align:right'>{v.get('entro24') or '—'}%</td><td style='text-align:right'>{v.get('attesa_mesi') or '—'} mesi</td></tr>"
                    for k, v in g.items() if v.get("n"))
    return f"""<div class="card"><h2>Come leggerlo</h2>
<p>Ogni lavoro pubblico, prima di andare in gara, riceve un <b>CUP</b>: è il momento in cui l'ente decide l'opera e ne indica costo e copertura.
Qui ci sono i lavori con il CUP attivo, da 150.000 € in su, per cui l'ANAC non registra ancora nessuna gara di lavori.</p>
<p>La <b>probabilità entro 12 mesi</b> non è una stima a occhio: è la quota di lavori simili (stessa fascia d'importo, stessa "età" del CUP) che negli anni scorsi sono andati davvero in gara nei 12 mesi successivi.
Molti CUP non diventano mai gara, perché il finanziamento salta o l'opera si fa con un altro CUP: per questo la probabilità conta più dell'elenco.</p>
<p><b>Cosa fare adesso:</b> tra 150.000 € e 1 milione l'ente può scegliere con procedura negoziata invitando almeno 5 imprese, prese da indagini di mercato o dai suoi elenchi di operatori.
Chi è già iscritto all'elenco dell'ente e alla sua piattaforma, e ha i requisiti pronti, è tra quelli che possono essere invitati.</p>
<div style="overflow-x:auto"><table style="min-width:600px;margin-top:10px"><tr><th>Lavori finanziati dal 2023</th><th style="text-align:right">Quanti</th><th style="text-align:right">In gara entro 6 mesi</th>
<th style="text-align:right">Entro 12</th><th style="text-align:right">Entro 24</th><th style="text-align:right">Attesa tipica</th></tr>{righe}</table></div></div>"""


def scrivi_pagine():
    R = regioni()
    if not R:
        return 0
    os.makedirs("g/arrivo/p", exist_ok=True)
    tot = sum(len(d["lavori"]) for d in R.values())
    val = sum(x["costo"] for d in R.values() for x in d["lavori"])
    alta = sum(1 for d in R.values() for x in d["lavori"] if (x.get("p12") or 0) >= 30)
    righe_r = ""
    n = 0
    for reg, d in sorted(R.items(), key=lambda kv: -sum(x["costo"] for x in kv[1]["lavori"])):
        L = d["lavori"]
        righe_r += (f'<tr><td><a href="{slug(reg)}.html">{html.escape(titolo(reg))}</a></td><td style="text-align:right">{num(len(L))}</td>'
                    f'<td style="text-align:right">{euro(sum(x["costo"] for x in L))}</td>'
                    f'<td style="text-align:right">{num(sum(1 for x in L if (x.get("p12") or 0) >= 30))}</td></tr>')
        # pagina regione: i 600 lavori più grandi, con filtro per categoria e provincia
        prov = sorted({p for x in L for p in x.get("prov") or [] if re.fullmatch(r"[A-Z]{2}", p or "")})
        cats = sorted({x["cat"] for x in L if x.get("cat")}, key=lambda c: (c[:2], int(re.sub(r"\D", "", c) or 0)))
        top = L[:600]
        corpo = (f'<div class="card"><h1>Lavori in arrivo in {html.escape(titolo(reg))}</h1>'
                 f'<p>{num(len(L))} lavori pubblici già finanziati e non ancora andati in gara, per {euro(sum(x["costo"] for x in L))}. {_frase_storico()}</p>' +
                 f'<p style="margin-top:12px"><select id="fc" onchange="gpFiltra()"><option value="">Tutte le categorie</option>'
                 + "".join(f'<option value="{html.escape(c)}">{html.escape(c)}</option>' for c in cats) + '</select>'
                 + '<select id="fp" onchange="gpFiltra()"><option value="">Tutte le province</option>'
                 + "".join(f'<option>{html.escape(p)}</option>' for p in prov) + '</select>'
                 + f'<span style="color:#86868b;font-size:13px"><span id="nv">{len(top)}</span> mostrati · province: '
                 + " ".join(f'<a href="p/{html.escape(p)}.html">{html.escape(p)}</a>' for p in prov) + '</span></p></div>'
                 + '<div class="card"><table><tr><th>Lavoro</th><th style="text-align:right">Importo</th><th style="text-align:center">Categoria</th>'
                   '<th style="text-align:center">Gara</th><th>Finanziato</th></tr>' + "".join(_riga(x) for x in top) + '</table>'
                 + (f'<p class="f" style="margin-top:12px">Mostrati i {len(top)} lavori più grandi su {len(L)}. Gli altri sono nelle pagine delle province.</p>' if len(L) > len(top) else "")
                 + '</div>' + _come_funziona() + FILTRO_JS)
        open(f"g/arrivo/{slug(reg)}.html", "w").write(_pagina(f"Lavori in arrivo in {titolo(reg)}", corpo))
        # versione leggera per l'anteprima della home: solo i segnali forti
        forti = [{"t": titolo(x["t"])[:140], "e": ente_bello(x["ente"]), "co": [titolo(c) for c in (x.get("comuni") or [])[:2]],
                  "v": x["costo"], "c": (x.get("cat") or "").replace(" ", ""), "p": x.get("p12"), "pr": bool(x.get("prog"))}
                 for x in L if x.get("prog") or (x.get("p12") or 0) >= 30]
        json.dump({"regione": reg, "lavori": forti}, open(f"g/arrivo/{slug(reg)}.json", "w"), ensure_ascii=False, separators=(",", ":"))
        n += 1
        for p in prov:
            Lp = [x for x in L if p in (x.get("prov") or [])][:800]
            cp = sorted({x["cat"] for x in Lp if x.get("cat")})
            corpo = (f'<div class="card"><h1>Lavori in arrivo in provincia di {html.escape(p)}</h1>'
                     f'<p>{len(Lp)} lavori pubblici già finanziati e non ancora andati in gara, per {euro(sum(x["costo"] for x in Lp))}. {_frase_storico()}</p>'
                     f'<p style="margin-top:12px"><select id="fc" onchange="gpFiltra()"><option value="">Tutte le categorie</option>'
                     + "".join(f'<option value="{html.escape(c)}">{html.escape(c)}</option>' for c in cp)
                     + f'</select><span style="color:#86868b;font-size:13px"><span id="nv">{len(Lp)}</span> mostrati · <a href="../{slug(reg)}.html">tutta la regione</a></span></p></div>'
                     + '<div class="card"><table><tr><th>Lavoro</th><th style="text-align:right">Importo</th><th style="text-align:center">Categoria</th>'
                       '<th style="text-align:center">Gara</th><th>Finanziato</th></tr>' + "".join(_riga(x, False) for x in Lp) + '</table></div>'
                     + _come_funziona() + FILTRO_JS)
            open(f"g/arrivo/p/{p}.html", "w").write(_pagina(f"Lavori in arrivo in provincia di {p}", corpo))
            n += 1
    corpo = (f'<div class="card"><h1>Lavori in arrivo</h1><p>I lavori pubblici già finanziati che non sono ancora andati in gara: sapere prima dove arriveranno '
             f'le gare ti dà mesi per iscriverti agli elenchi degli enti, preparare i requisiti e cercare i partner.</p>'
             f'<div><span class="k"><b>{num(tot)}</b>lavori senza gara</span><span class="k"><b>{euro(val)}</b>valore</span>'
             f'<span class="k"><b>{num(alta)}</b>con probabilità alta (≥30%)</span></div><p style="margin-top:10px">{_frase_storico()}</p></div>'
             + '<div class="card"><table style="min-width:480px"><tr><th>Regione</th><th style="text-align:right">Lavori</th><th style="text-align:right">Valore</th>'
               '<th style="text-align:right">Probabilità alta</th></tr>' + righe_r + '</table></div>' + _come_funziona())
    open("g/arrivo/index.html", "w").write(_pagina("Lavori in arrivo", corpo))
    return n + 1


def per_utente(u, max_n=6):
    """Lavori in arrivo per il blocco email: regione dell'impresa, categorie probabili tra le sue SOA, i più probabili e grandi."""
    R = regioni()
    regs = [x.strip() for x in re.split(r"[,;/]+", u.get("regione") or "") if x.strip() and x.strip().lower() != "tutta italia"]
    soa = {c.replace(" ", "") for c in u.get("soa") or []}
    pool = []
    for reg, d in R.items():
        if regs and not any(slug(r) == slug(reg) for r in regs):
            continue
        for x in d["lavori"]:
            if soa and (x.get("cat") or "").replace(" ", "") not in soa:
                continue
            # solo i segnali forti: progettazione già affidata, oppure probabilità di gara entro 12 mesi dal 30% in su
            if not x.get("prog") and (x.get("p12") or 0) < 30:
                continue
            pool.append((reg, x))
    pool.sort(key=lambda t: (not t[1].get("prog"), -(t[1].get("p12") or 0), -t[1]["costo"]))
    return pool[:max_n], len(pool)


def blocco_email(u, INK="#1d1d1f", INK2="#6e6e73", INK3="#86868b", BLU="#007aff"):
    sel, tot = per_utente(u)
    if not sel:
        return ""
    e = html.escape
    reg0 = sel[0][0]
    righe = "".join(f"""<tr><td style="padding:12px 0;border-top:1px solid #f0f0f3">
<div style="font-size:12px;color:{INK3}">{e(ente_bello(x['ente']))} · {e(', '.join(titolo(c) for c in x.get('comuni') or [])[:60])}</div>
<div style="font-size:14px;color:{INK};margin:3px 0">{e(titolo(x['t'])[:150])}</div>
<div style="font-size:12px;color:{INK2}">{euro(x['costo'])} · probabile <b>{e((x.get('cat') or '').replace(' ', ''))}</b> · gara entro 12 mesi: <b style="color:{BLU}">{x['p12']}%</b>{' · progettazione già affidata' if x.get('prog') else ''}</div></td></tr>""" for _, x in sel)
    cat = next(iter(u.get("soa") or []), "").replace(" ", "")
    link = f"{SITE}g/arrivo/{slug(reg0)}.html" + (f"?cat={cat}" if cat else "")
    return (f"""<div style="margin:34px 0 14px"><div style="font-size:13px;font-weight:600;color:{BLU};margin-bottom:4px">Lavori in arrivo</div>
<div style="font-size:24px;font-weight:700;letter-spacing:-.03em;color:{INK}">Le gare che usciranno</div>
<div style="font-size:14px;color:{INK2};margin-top:4px">Lavori già finanziati nella tua zona e nelle tue categorie, non ancora in gara, solo quelli più vicini alla gara ({tot} in tutto). Tra 150.000 € e 1 milione l'ente invita almeno 5 imprese, scelte con indagini di mercato o dai suoi elenchi: conviene iscriversi adesso.</div></div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:22px;border:1px solid #ececf0"><tr><td style="padding:4px 22px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{righe}</table>
<div style="padding-top:10px"><a href="{e(link)}" style="color:{BLU};font-size:14px;font-weight:600;text-decoration:none">Tutti i lavori in arrivo →</a></div></td></tr></table>""")
