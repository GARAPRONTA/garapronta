"""NIENTE SCARICHI DOPPI (richiesta del titolare, 29/12/2026).

GitHub avvia lo scarico delle 04:17 anche con 8 ore di ritardo: verso mezzogiorno riscaricava gli stessi avvisi, faceva ripartire
tutti i programmi dei documenti e teneva ferma l'email. Lo usa .github/workflows/giornaliera.yml, solo per i giri a orario.
Stampa "SI" se il giro si può annullare, altrimenti "NO" con il motivo. Nel dubbio dice sempre NO: si scarica come al solito.
"""
import datetime as dt, gzip, json, os, urllib.request
from zoneinfo import ZoneInfo
ROMA = ZoneInfo("Europe/Rome")


def giri_riusciti():
    r = urllib.request.Request("https://api.github.com/repos/GARAPRONTA/garapronta/actions/workflows/giornaliera.yml/runs?status=success&per_page=20",
                               headers={"User-Agent": "GaraPronta"})
    if os.environ.get("GITHUB_TOKEN"):
        r.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    return json.load(urllib.request.urlopen(r, timeout=30))["workflow_runs"]


def perche_scaricare(adesso=None, giri=giri_riusciti, base="."):
    """Vuoto = gli avvisi di ieri ci sono già tutti."""
    adesso = adesso or dt.datetime.now(ROMA)
    if adesso.hour >= 18:
        return "giro serale: scarica gli avvisi di oggi"
    ieri = adesso.date() - dt.timedelta(days=1)
    try:
        avvisi = json.load(gzip.open(f"{base}/data/{ieri:%Y/%m/%d}.json.gz", "rt"))
    except Exception as e:
        return f"avvisi del {ieri:%d/%m} mancanti o non leggibili ({type(e).__name__})"
    if not avvisi and ieri.weekday() < 5:          # il sabato e la domenica ANAC può non avere avvisi
        return f"nessun avviso salvato per il {ieri:%d/%m}, giorno feriale: si riprova"
    if not os.path.exists(f"{base}/testi/{ieri:%Y/%m/%d}/rapporto.json"):
        return f"documenti del {ieri:%d/%m} non ancora cercati"
    try:                                            # il file può venire dal giro serale, a giornata non finita: serve un giro riuscito dopo mezzanotte
        mezzanotte = dt.datetime.combine(adesso.date(), dt.time(0), ROMA)
        fatti = [x for x in giri() if x["conclusion"] == "success" and x["event"] in ("schedule", "push")
                 and mezzanotte <= dt.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")) <= adesso]
    except Exception as e:
        return f"elenco dei giri non leggibile ({type(e).__name__})"
    return "" if fatti else "nessuno scarico riuscito dopo la mezzanotte"


if __name__ == "__main__":
    try:
        m = perche_scaricare()
    except Exception as e:
        m = f"controllo non riuscito ({e!r})"
    print(f"NO: {m}" if m else "SI")
