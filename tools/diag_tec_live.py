"""Affidamenti di SERVIZI TECNICI visti sulle piattaforme pubbliche (famiglia TuttoGare/ASMECOMM) prima che escano su ANAC.
Misura: quanti si vedono mentre sono ancora aperti, con quale scadenza, e quanti giorni prima di ANAC. Solo elenchi pubblici,
come GaraPronta, una richiesta al secondo. Scrive indici/tecnici_live.json.gz e docs/diag/tec_live.txt."""
import glob, gzip, html, json, os, re, statistics as st, sys, time, urllib.parse, urllib.request
from collections import Counter
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inviti_live as IL

GG = 45
ORA = datetime.utcnow() + timedelta(hours=1)
os.makedirs("docs/diag", exist_ok=True)
F = open("docs/diag/tec_live.txt", "w")


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True); F.write(s + "\n"); F.flush()


def apri(u, t=25):
    return urllib.request.urlopen(urllib.request.Request(u, headers=IL.UA), timeout=t, context=IL.CTX).read().decode("utf-8", "replace")


pul = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def dt(s):
    for f in ("%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime((s or "").strip(), f)
        except ValueError:
            pass


def codice_tecnici(h):
    """Valore del filtro 'Servizi tecnici' nella pagina pubblica dell'elenco."""
    t = apri(f"https://{h}/gare/index.php")
    for sel in re.findall(r"<select.*?</select>", t, re.S):
        for v, n in re.findall(r"<option[^>]*value=[\"']?([^\"'>]*)[\"']?[^>]*>(.*?)<", sel, re.S):
            if re.search(r"servizi tecnici", n, re.I):
                return v, [(a, pul(b)) for a, b in re.findall(r"<option[^>]*value=[\"']?([^\"'>]*)[\"']?[^>]*>(.*?)<", sel, re.S)]
    return None, [re.sub(r"\s+", " ", x)[:200] for x in re.findall(r"<select.*?</select>", t, re.S)][:5]


def leggi(h, tip):
    out = []
    for pag in range(40):
        q = urllib.parse.urlencode({"draw": 1, "start": pag * 40, "length": 40, "stato": "", "tipologia": tip, "criterio": "", "procedura": "", "ente": "", "somma_urgenza": 0, "finanza_progetto": 0, "pari_opportunita": 0})
        righe = json.loads(apri(f"https://{h}/gare/table.php?{q}")).get("data") or []
        vecchie = 0
        for r in righe:
            i = next((i for i, c in enumerate(r) if "dettaglio.php" in str(c)), None)
            if i is None:
                continue
            c, t = [pul(str(x)) for x in r], pul(r[i])
            p = dt(c[i + 2])
            if p and (ORA - p).days > GG:
                vecchie += 1; continue
            m = re.search(r"Procedura: (.*?) Fase: (.*?) Tipologia: (Servizi tecnici|Servizi|Lavori|Forniture\S*|\S+) (.*)", t)
            cig = next((x for x in c[:i] if re.fullmatch(r"[A-Z0-9]{10}", x) and not x.isdigit()), None)
            cup = next((x for x in c[:i] if re.fullmatch(r"[A-Z]\d{2}[A-Z0-9]{12}", x)), None)
            cod = re.search(r"codice=(\d+)", str(r[i]))
            out.append({"h": h, "cod": cod and cod[1], "stato": c[1], "cig": cig, "cup": cup, "proc": m and m[1], "fase": m and m[2], "tip": m and m[3], "t": (m[4] if m else t)[:300],
                        "v": c[i + 1], "pub": c[i + 2], "scad": c[i + 3], "ente": c[i + 4] if len(c) > i + 4 else ""})
        time.sleep(1)
        if len(righe) < 40 or vecchie == len(righe):
            break
    return out


H = sorted(IL.host_da_avvisi())
log("piattaforme", len(H))
tip = None
for h in ["piattaforma.asmecomm.it", "comunelaquila.tuttogare.it"]:
    try:
        v, op = codice_tecnici(h); log(h, "filtro servizi tecnici:", v, "|", str(op)[:900]); tip = tip or v
    except Exception as ex:
        log(h, "errore", repr(ex)[:200])
if tip is None:
    log("filtro non trovato: leggo tutte le tipologie e tengo i servizi tecnici")
R, err = [], {}
for i, h in enumerate(H):
    try:
        R += [x for x in leggi(h, tip or "") if (x["tip"] or "") == "Servizi tecnici" or tip]
    except Exception as ex:
        err[h] = repr(ex)[:80]
    time.sleep(.6)
    if i % 100 == 0:
        print(i, len(R), len(err), flush=True)
json.dump({"ora": ORA.isoformat(timespec="minutes"), "righe": R, "errori": err}, gzip.open("indici/tecnici_live.json.gz", "wt"), ensure_ascii=False)
log(f"righe ultimi {GG} giorni {len(R)} · errori {len(err)} · tipologie {dict(Counter(x['tip'] for x in R))}")
log("procedure", Counter(x["proc"] for x in R).most_common(12))
log("stati", Counter(x["stato"] for x in R).most_common(12))
AN = {}
for f in sorted(glob.glob("data/*/*/*.json.gz"))[-60:]:
    g = re.search(r"data/(\d{4})/(\d\d)/(\d\d)", f).groups()
    for a in json.load(gzip.open(f, "rt")):
        for it in a.get("items") or []:
            if it.get("cig"):
                AN.setdefault(it["cig"].upper(), datetime(*map(int, g)))
D = [x for x in R if re.search(r"affidamento diretto", x["proc"] or "", re.I)]
con = [x for x in D if dt(x["scad"])]
log(f"\naffidamenti diretti {len(D)} · con una scadenza per le offerte {len(con)} ({100 * len(con) // max(1, len(D))}%)")
dur = [(dt(x["scad"]) - dt(x["pub"])).days for x in con if dt(x["pub"])]
if dur:
    log("giorni tra pubblicazione e scadenza: mediana", st.median(dur), "·", dict(sorted(Counter(min(d, 15) for d in dur).items())))
for nome, L in (("con scadenza", con), ("senza scadenza", [x for x in D if not dt(x["scad"])])):
    an = [(AN[x["cig"]] - dt(x["pub"])).days for x in L if x["cig"] in AN and dt(x["pub"])]
    if an:
        log(f"{nome}: anticipo della piattaforma su ANAC, in giorni (su {len(an)} ritrovati in ANAC): mediana {st.median(an)} ·", dict(sorted(Counter(max(-1, min(d, 20)) for d in an).items())))
ap = [x for x in R if dt(x["scad"]) and dt(x["scad"]) > ORA]
log(f"\nAPERTI ADESSO (scadenza futura): {len(ap)} · per procedura {Counter(x['proc'] for x in ap).most_common(8)} · stati {Counter(x['stato'] for x in ap).most_common(6)} · già su ANAC {sum(x['cig'] in AN for x in ap)}")
for x in sorted(ap, key=lambda x: dt(x["scad"]))[:60]:
    log(f"  {x['scad']} | pub {x['pub']} | {x['proc']} | {x['stato']} | € {x['v']} | {x['ente']} | {x['t'][:90]} | ANAC {'sì' if x['cig'] in AN else 'no'} | https://{x['h']}/gare/dettaglio.php?codice={x['cod']}")
senza = [x for x in D if not dt(x["scad"]) and not re.search("aggiudic|esito|conclus|annull|revoc|desert", x["stato"], re.I)]
log(f"\naffidamenti diretti senza scadenza e NON ancora aggiudicati: {len(senza)} ·", Counter(x["stato"] for x in senza).most_common(8))
for x in senza[:25]:
    log(f"  pub {x['pub']} | {x['stato']} | € {x['v']} | {x['ente']} | {x['t'][:90]} | ANAC {'sì' if x['cig'] in AN else 'no'}")
log("fine")
