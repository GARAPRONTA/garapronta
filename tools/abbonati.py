"""Gare degli abbonati: per ogni abbonato (pipeline/abbonati.json) tutte le gare e le indagini di lavori ancora aperte
nelle sue categorie e regioni (anche dove la sua categoria è secondaria), e per ognuna cosa manca.

  python tools/abbonati.py gare        -> abbonati/gare.json (stato di ogni gara) + riepilogo
  python tools/abbonati.py documenti   -> riprova i documenti mancanti, falliti o parziali (pipeline/documenti.py, giorno per giorno)
  python tools/abbonati.py schede      -> scheda web per OGNI gara di lavori ancora aperta in Italia (niente link rotti)
"""
import glob, gzip, html, json, os, re, subprocess, sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "pipeline")
import garapronta as g

ORA = datetime.now(timezone.utc)
TIPI = ("BANDI", "INDAGINI_DI_MERCATO_SOTTO_SOGLIA", "INDAGINI_DI_MERCATO_PARI_O_SOPRA_SOGLIA", "AVVISI_DI_PRE-INFORMAZIONE_INDITTIVI")
NON_RIPROVARE = ()   # dal 19/12/2026 si riprovano anche le gare "riservate": la pagina può diventare pubblica
PRINCIPALI = ("disciplinare", "bando", "lettera_invito", "avviso", "capitolato", "computo", "relazione", "progetto", "elenco_prezzi")


def aperta(a, it, giorno):
    if g.chiusa_sul_portale(it):      # annullata, revocata, aggiudicata... sul portale: non si propone più al cliente
        return False
    s = g.scad_di(it, a)
    if not s:                       # scadenza non scritta nell'avviso: la teniamo se pubblicato da poco
        return giorno >= (ORA - timedelta(days=45)).strftime("%Y/%m/%d")
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)) >= ORA
    except Exception:
        return True


def gare_aperte():
    """{cig: (giorno, avviso, item)} per tutte le gare di lavori ancora aperte (ultimo anno)."""
    out = {}
    da = (ORA - timedelta(days=365)).strftime("%Y/%m/%d")
    for f in sorted(glob.glob("data/20*/*/*.json.gz")):
        giorno = f[5:15]
        if giorno < da:
            continue
        for a in json.load(gzip.open(f, "rt")):
            if a.get("tipo") != "avviso" or a.get("tipologia") not in TIPI:
                continue
            for it in a.get("items") or []:
                if (it.get("natura") or "").lower() in ("lavori", "works") and it.get("cig") and aperta(a, it, giorno):
                    out[it["cig"]] = (giorno, a, it)
    return out


def profili():
    out = []
    for p in json.load(open("pipeline/abbonati.json"))["abbonati"]:
        soa, classi = g.leggi_soa(p["soa"])
        out.append({**p, "soa": soa, "classi": classi, "settore": p.get("settore") or "Lavori edili", "enti": [], "no_enti": []})
    if os.path.exists("pipeline/zone.json"):      # regioni degli iscritti di impianti e servizi tecnici, messe da tools/zone.py
        for z in json.load(open("pipeline/zone.json"))["zone"]:
            if not any(p["settore"] == z["settore"] and z["regione"] in g.regioni_di(p) for p in out):
                out.append({"nome": f'{z["settore"]} · {z["regione"]}', "piva": f'ZONA {z["settore"]} {z["regione"]}', "email": "", "soa": [], "classi": {}, "regione": z["regione"],
                            "settore": z["settore"], "enti": [], "no_enti": []})
    return out


def stato(cig, giorno):
    """Cosa abbiamo per questa gara: esito documenti, tipi di documento, computo, resoconto, scheda."""
    esito, tipi, mancanti, elencati = "mai provati", set(), 0, None
    rp = f"testi/{giorno}/rapporto.json"
    if os.path.exists(rp):
        for r in json.load(open(rp)):
            if r["cig"] == cig:
                esito, mancanti, elencati = r["esito"], r.get("mancanti") or 0, r.get("elencati")
    for f in glob.glob(f"testi/*/*/*/{cig}/testi.json.gz") + glob.glob(f"testi/*/*/*/{cig}/computo.json.gz"):
        try:
            tipi |= {d.get("tipo") for d in json.load(gzip.open(f, "rt")) if (d.get("testo") or "").strip()}
        except Exception:
            pass
    computo = bool(glob.glob(f"testi/*/*/*/{cig}/computo.json.gz"))
    reso = False
    rf = f"resoconti/{giorno}.json"
    if os.path.exists(rf):
        try:
            reso = cig in json.load(open(rf))
        except Exception:
            pass
    # parziale = mancano documenti che la pagina della gara elenca, o mancano bando/disciplinare: si riprova e la mail non li dà per certi
    parziale = esito == "ok" and (bool(mancanti) or not (tipi & {"disciplinare", "bando", "lettera_invito", "avviso"}))
    return {"documenti": esito, "tipi": sorted(t for t in tipi if t), "computo": computo, "cosa_si_fa": reso,
            "scheda": os.path.exists(f"g/{cig}.html"), "parziale": parziale, "mancanti": mancanti, "elencati": elencati}


def gare():
    tutte = gare_aperte()
    per_giorno = defaultdict(list)
    for cig, (giorno, a, it) in tutte.items():
        per_giorno[giorno].append(dict(a, items=[it]))
    out = {}
    import settori as S
    aperte_settori = None
    for p in profili():
        if p["settore"] in S.ATTIVI:
            import settori_aperte as SA
            aperte_settori = aperte_settori or SA.aperte()
            for gi, a, it, _ in SA.per_utente(aperte_settori, p):
                x = out.setdefault(it["cig"], {"giorno": gi, "ente": a.get("ente"), "titolo": (it.get("descr") or a.get("titolo") or "")[:120],
                                               "link": a.get("link"), "abbonati": [], "settore": p["settore"] if (it.get("natura") or "").lower() != "lavori" else "Lavori edili"})
                if p["piva"] not in x["abbonati"]:
                    x["abbonati"].append(p["piva"])
            continue
        avvisi = [a for l in per_giorno.values() for a in l]
        b, i, _, _ = g.per_iscritto(avvisi, p)
        # giorno per giorno, come nella mail: entrano anche le gare delle regioni vicine che la mail di quel giorno ha mandato
        for l in per_giorno.values():
            bg, ig, _, _ = g.per_iscritto(l, p)
            b, i = b + bg, i + ig
        soa = set(p["soa"])
        cercano = [(a, it) for a in avvisi for it in a["items"] if it.get("cat") and g.prevalente(it) not in soa
                   and soa & set(it["cat"]) and g.regione(it) in g.regioni_di(p)]
        for a, it in b + i + cercano:
            giorno = tutte[it["cig"]][0]
            x = out.setdefault(it["cig"], {"giorno": giorno, "ente": a.get("ente"), "titolo": (it.get("descr") or a.get("titolo") or "")[:120],
                                           "link": a.get("link"), "abbonati": []})
            if p["piva"] not in x["abbonati"]:
                x["abbonati"].append(p["piva"])
    for cig, x in out.items():
        x.update(stato(cig, x["giorno"]))
    os.makedirs("abbonati", exist_ok=True)
    json.dump({"aggiornato": ORA.isoformat(), "gare": out}, open("abbonati/gare.json", "w"), ensure_ascii=False, indent=1)
    c = Counter()
    for x in out.values():
        c["gare"] += 1
        c["scheda"] += x["scheda"]
        c["documenti ok"] += x["documenti"] == "ok" and not x["parziale"]
        c["documenti parziali"] += x["parziale"]
        c["computo"] += x["computo"]
        c["cosa si fa"] += x["cosa_si_fa"]
    print("Gare degli abbonati:", dict(c))
    print("Esiti documenti:", dict(Counter(re.sub(r"\(.*", "", x["documenti"]).strip() for x in out.values())))
    return out


def documenti():
    out = json.load(open("abbonati/gare.json"))["gare"] if os.path.exists("abbonati/gare.json") else gare()
    da_fare = defaultdict(list)
    for cig, x in out.items():
        if x["documenti"].startswith(NON_RIPROVARE):
            continue
        if os.environ.get("TUTTE") or x["documenti"] != "ok" or x["parziale"] or (not x["computo"] and x.get("settore", "Lavori edili") == "Lavori edili"):   # TUTTE=1: si riscaricano tutte
            da_fare[x["giorno"]].append(cig)
    for giorno, cigs in sorted(da_fare.items()):
        d = datetime.strptime(giorno, "%Y/%m/%d").strftime("%d/%m/%Y")
        print(f"== {d}: riprovo {len(cigs)} gare dell'abbonato", flush=True)
        prima = {c: _firma_documenti(giorno, c) for c in cigs}
        try:
            subprocess.run([sys.executable, "pipeline/documenti.py"], env={**os.environ, "DATA": d, "SOLO_CIG": ",".join(cigs)}, timeout=2400)
        except Exception as ex:
            print("   non riuscito:", ex, flush=True)
        # documenti nuovi arrivati (es. disciplinare o progetto che prima mancavano): resoconto e controllo fatti sui
        # documenti di prima non valgono più, li tolgo e l'attività della notte li riscrive
        for c in cigs:
            dopo = _firma_documenti(giorno, c)
            if prima[c] and dopo - prima[c]:
                print(f"   {c}: nuovi documenti {sorted(dopo - prima[c])[:5]} -> resoconto da rifare", flush=True)
                for cart in ("resoconti", "coerenza2"):
                    f = f"{cart}/{giorno}.json"
                    if os.path.exists(f):
                        try:
                            j = json.load(open(f))
                            if j.pop(c, None) is not None:
                                json.dump(j, open(f, "w"), ensure_ascii=False, indent=1)
                        except Exception:
                            pass
    gare()


def _firma_documenti(giorno, cig):
    """Nomi dei documenti già letti di una gara."""
    f = f"testi/{giorno}/{cig}/testi.json.gz"
    try:
        return {os.path.basename(x["nome"]) for x in json.load(gzip.open(f, "rt"))}
    except Exception:
        return set()


def schede():
    """Scheda di ogni gara di lavori ancora aperta (con il resoconto del suo giorno, se c'è)."""
    per_giorno = defaultdict(list)
    for cig, (giorno, a, it) in gare_aperte().items():
        per_giorno[giorno].append(dict(a, items=[it], tipologia=("BANDI" if a["tipologia"] in ("BANDI", "AVVISI_DI_PRE-INFORMAZIONE_INDITTIVI")
                                                                 else "INDAGINI_DI_MERCATO_SOTTO_SOGLIA")))
    n = 0
    for giorno, avvisi in sorted(per_giorno.items()):
        rp = f"resoconti/{giorno}.json"
        g.RESOCONTI = json.load(open(rp)) if os.path.exists(rp) else {}
        g._COERENZA.clear()
        try:
            n += g.scrivi_schede(avvisi)
        except Exception as ex:
            print("  schede", giorno, ex, flush=True)
    print("Schede delle gare aperte scritte:", n)
    avvisa_chiuse()


def avvisa_chiuse():
    """Scheda di una gara che il portale dà per annullata/revocata/aggiudicata: avviso in testa, così nessuno la crede aperta."""
    g.esito_documenti({"cig": ""})
    k = 0
    for cig, r in g._RAPPORTI.items():
        f = f"g/{cig}.html"
        if cig == "_" or not os.path.exists(f) or not g.chiusa_sul_portale({"cig": cig}):
            continue
        h = open(f, encoding="utf-8").read()
        if 'id="gara-chiusa"' in h:
            continue
        avviso = ('<div id="gara-chiusa" style="background:#b91c1c;color:#fff;padding:14px 18px;font:600 16px/1.4 system-ui,sans-serif">'
                  f'Gara non più aperta. Sul portale dell\'ente risulta: {html.escape(r.get("stato_portale") or "")}. '
                  'Le informazioni sotto sono solo per memoria.</div>')
        h = re.sub(r"(<body[^>]*>)", r"\1" + avviso.replace("\\", "\\\\"), h, count=1)
        open(f, "w", encoding="utf-8").write(h)
        k += 1
    print("Schede di gare chiuse sul portale con avviso:", k)
    note_manuali()


def note_manuali():
    """REGOLA (19/12/2026): quando i dati di una gara sono incompleti si fa un controllo a mano sul sito dell'ente.
    Il risultato (abbonati/controllo_manuale.json) va in testa alla scheda, con data e link della pagina controllata."""
    try:
        man = json.load(open("abbonati/controllo_manuale.json"))
    except Exception:
        return
    k = 0
    for cig, m in man.items():
        f = f"g/{cig}.html"
        if not os.path.exists(f):
            continue
        h = open(f, encoding="utf-8").read()
        h = re.sub(r'<div id="controllo-manuale".*?</div>', "", h, flags=re.S)
        d = datetime.fromisoformat(m["data"]).strftime("%d/%m/%Y")
        box = ('<div id="controllo-manuale" style="background:#fef3c7;color:#78350f;padding:14px 18px;'
               'font:15px/1.5 system-ui,sans-serif;border-bottom:1px solid #f59e0b">'
               f'<b>Controllo a mano sul portale ({d})</b><br>{html.escape(m["esito"])}<br>'
               f'<a href="{html.escape(m["url"])}" style="color:#78350f">Apri la pagina della gara</a></div>')
        h = re.sub(r'(<body[^>]*>(?:<div id="gara-chiusa".*?</div>)?)', lambda x: x.group(1) + box, h, count=1, flags=re.S)
        open(f, "w", encoding="utf-8").write(h)
        k += 1
    print("Schede con controllo a mano:", k)
    da_guardare()


def da_guardare():
    """Elenco breve: gare degli abbonati ancora incomplete DOPO tutti i giri automatici (server italiano con Chrome
    compreso) e senza controllo a mano registrato. Sono le uniche da guardare a mano sul portale."""
    try:
        gare_ab = json.load(open("abbonati/gare.json"))["gare"]
    except Exception:
        return
    try:
        man = json.load(open("abbonati/controllo_manuale.json"))
    except Exception:
        man = {}
    out = {}
    for cig, x in gare_ab.items():
        if x.get("documenti") == "ok" and not x.get("parziale"):
            continue
        m = man.get(cig)
        if m and m.get("data", "") >= (ORA - timedelta(days=3)).strftime("%Y-%m-%d"):
            continue
        out[cig] = {"giorno": x.get("giorno"), "ente": x.get("ente"), "link": x.get("link"),
                    "motivo": x.get("documenti") + (" (documenti parziali)" if x.get("parziale") else "")}
    json.dump({"aggiornato": ORA.strftime("%Y-%m-%d %H:%M"), "gare": out}, open("abbonati/da_guardare.json", "w"),
              ensure_ascii=False, indent=1)
    print("Gare da guardare a mano:", len(out))


if __name__ == "__main__":
    {"gare": gare, "documenti": documenti, "schede": schede}[sys.argv[1] if len(sys.argv) > 1 else "gare"]()
