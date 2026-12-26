"""L'EMAIL PARTE SOLO QUANDO TUTTE LE ANALISI SONO FINITE (richiesta del titolare, 26/12/2026).

Stampa "PRONTA" oppure "ASPETTA" con i motivi. La usano .github/workflows/invio.yml (che senza PRONTA non spedisce) e l'attività del mattino.
  1. gli avvisi ANAC del giorno prima sono scaricati e i loro documenti cercati;
  2. nessun programma che porta gare o documenti è in corso o in coda, e il giro dei documenti degli abbonati è finito DOPO l'ultimo scarico;
  3. nessuna gara degli abbonati con i documenti completi aspetta ancora l'analisi;
  4. Gazzetta europea, siti degli enti e piattaforme sono di stanotte (dalle 11 non bloccano più: sono avvisi in più, non analisi).
Se un giorno l'email non parte, quella dopo comprende anche le gare di quel giorno.
"""
import datetime as dt, json, os, sys, urllib.request
from zoneinfo import ZoneInfo
ROMA = ZoneInfo("Europe/Rome")
PROGRAMMI = {"giornaliera": "avvisi ANAC", "documenti": "documenti delle gare", "abbonati": "documenti degli abbonati", "ted": "Gazzetta europea",
             "siti-enti": "siti degli enti", "piattaforme": "piattaforme degli enti"}


def giri(nome):
    r = urllib.request.Request(f"https://api.github.com/repos/GARAPRONTA/garapronta/actions/workflows/{nome}.yml/runs?per_page=15", headers={"User-Agent": "GaraPronta"})
    if os.environ.get("GITHUB_TOKEN"):
        r.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    return json.load(urllib.request.urlopen(r, timeout=30))["workflow_runs"]


def giorni_da_coprire(oggi):
    """I giorni degli avvisi per l'email di oggi: ieri, più quelli delle email non partite (al massimo 4 giorni)."""
    out = [oggi - dt.timedelta(days=1)]
    for k in range(1, 4):
        if os.path.exists(f"inviati/{oggi - dt.timedelta(days=k):%Y-%m-%d}"):
            break
        out.insert(0, oggi - dt.timedelta(days=k + 1))
    return out


def motivi(adesso=None, giri=giri, da_fare=None):
    adesso = adesso or dt.datetime.now(ROMA)
    ieri = adesso.date() - dt.timedelta(days=1)
    M = []
    if not os.path.exists(f"data/{ieri:%Y/%m/%d}.json.gz"):
        M.append(f"avvisi ANAC del {ieri:%d/%m} non ancora scaricati")
    elif not os.path.exists(f"testi/{ieri:%Y/%m/%d}/rapporto.json"):
        M.append(f"documenti delle gare del {ieri:%d/%m} non ancora cercati")
    fine = {}
    for p, nome in PROGRAMMI.items():
        try:
            R = giri(p)
        except Exception as e:
            M.append(f"{nome}: stato non leggibile ({type(e).__name__})")      # nel dubbio si aspetta
            continue
        if any(x["status"] != "completed" for x in R):
            M.append(f"{nome}: programma ancora in corso")
        fine[p] = max((x["updated_at"] for x in R if x["conclusion"] == "success"), default="")
        fine[p + "/inizio"] = max((x["created_at"] for x in R if x["conclusion"] == "success"), default="")
    if fine.get("giornaliera") and fine.get("abbonati/inizio", "") < fine.get("giornaliera/inizio", ""):
        M.append("documenti degli abbonati: il giro dopo l'ultimo scarico non è finito")
    if adesso.hour < 11:
        sera = dt.datetime.combine(ieri, dt.time(18), ROMA).timestamp()
        for p in ("ted", "siti-enti", "piattaforme"):
            try:
                ultimo = int(open(f"diag/ultimo_{p}").read())
            except Exception:
                ultimo = 0
            if ultimo < sera:
                M.append(f"{PROGRAMMI[p]}: manca il giro di stanotte")
    if da_fare is None:
        os.environ["MAX_GARE"] = "10000"
        sys.path[:0] = ["tools", "pipeline"]
        os.environ.setdefault("BASE_MAX", "analisi")
        import max_prova      # come l'attività: nessuna chiave API
        import catena
        da_fare = catena.da_fare
    try:
        for c, g in da_fare():
            M.append(f"gara {c} del {g}: analisi non finita")
    except Exception as e:
        M.append(f"elenco delle gare da analizzare non leggibile ({e!r})")
    return M


def avvisa(M):
    """Una volta al giorno, dalle 13: il titolare sa che l'email è ferma e perché."""
    adesso = dt.datetime.now(ROMA)
    F = "abbonati/attesa_email.json"
    if adesso.hour < 13 or (os.path.exists(F) and json.load(open(F)).get("avvisato") == f"{adesso:%Y-%m-%d}"):
        return
    key = os.environ.get("BREVO_API_KEY")
    if not key:
        return
    import html
    sys.path.insert(0, "pipeline")
    import garapronta as G
    G.invia(key, os.environ.get("AVVISI_A") or "garapronta@gmail.com", "GaraPronta · l'email di oggi è ferma: analisi non finite",
            "<p>L'email agli iscritti non è ancora partita perché manca:</p><ul>" + "".join(f"<li>{html.escape(x)}</li>" for x in M[:30]) +
            "</ul><p>Parte da sola appena tutto è finito, entro le 18. Altrimenti le gare di oggi entrano nell'email di domani.</p>")
    json.dump({"avvisato": f"{adesso:%Y-%m-%d}", "motivi": M}, open(F, "w"), ensure_ascii=False, indent=1)
    print("Titolare avvisato")


if __name__ == "__main__":
    M = motivi()
    oggi = dt.datetime.now(ROMA).date()
    print("PRONTA" if not M else "ASPETTA\n" + "\n".join("- " + x for x in M))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"pronta={'' if M else '1'}\ngiorni={' '.join(f'{g:%d/%m/%Y}' for g in giorni_da_coprire(oggi))}\n")
        if M and "avvisa" in sys.argv:
            avvisa(M)
