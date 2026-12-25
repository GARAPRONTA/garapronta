"""Indice dei settori "Impianti e manutenzioni" e "Servizi tecnici" (indici/settori.json.gz), dagli avvisi ANAC degli ultimi 12 mesi:
  enti     chi affida, a chi, quanto e quando
  esiti    gare concluse con importo, ribasso e vincitore
  scadono  contratti di manutenzione con la fine scritta dall'ente (prossimi 6 mesi), se non risulta già un nuovo affidamento
Si rifà una volta a settimana (con FORZA=1 subito)."""
import datetime as dt, glob, gzip, json, os, re, sys
from collections import Counter
from multiprocessing import Pool
sys.path.insert(0, "pipeline")
import garapronta as g, settori as S
# un contratto "da riaffidare" è un servizio che torna ogni anno, non un intervento unico
RICORRE = re.compile(r"manutenzion\w+ (?:ordinari|programmat|periodic|annual|semestral|degli|dell|del |di |impiant|ascensor|estintor|presid|e )|conduzion|terzo responsabile|global service|gestione (?:e |degli|dell|del )|assistenza (?:tecnica )?e manutenz|verific\w+ periodic", re.I)
UNICO = re.compile(r"straordinari(?!\w*[^.]{0,40}ordinari)|integrazion|ripristin|adeguament|\blavori\b|sostituzion|fornitur|sorveglian|vigilan|centralin|una tantum|urgen|guast|riparaz|noleggi|occasional|quinto|proroga|interventi vari|analisi|semestre|trimestre|efficientament|installaz|realizzaz|eventi", re.I)
F = "indici/settori.json.gz"
OGGI = dt.date.today()


def leggi(f):
    out, giorno = [], f[5:15]
    try:
        A = json.load(gzip.open(f, "rt"))
    except Exception:
        return out
    for a in A:
        t = a.get("tipologia") or ""
        k = "D" if t.startswith("AFFIDAMENTI_DIR") else "R" if t == "RISULTATI" else "B" if t == "BANDI" or t.startswith("INDAGINI") else None
        if a.get("tipo") != "avviso" or not k:
            continue
        for it in a.get("items") or []:
            d = S.di(a, it)
            if not d or not it.get("cig"):
                continue
            testo = (it.get("descr") or "") if len(it.get("descr") or "") > 25 else (a.get("titolo") or it.get("descr") or "")
            out.append({"k": k, "s": d[0], "sp": d[1], "cig": it["cig"], "g": giorno, "ente": a.get("ente"), "cf": a.get("cf_ente") or (g.ente_anac(a.get("ente")) or {}).get("cf") or "", "nome": g._nome(a.get("ente")),
                        "reg": S.regioni_di(a, it), "t": testo[:300], "v": it.get("valore"), "w": it.get("vincente"),
                        "chi": g.imprese(it)[:3], "nat": it.get("natura"),
                        "fine": S.fine_contratto((it.get("descr") or "") + " " + (a.get("titolo") or ""), giorno) if d[0] == S.IMPIANTI else None})
    return out


def main():
    if os.path.exists(F) and not os.environ.get("FORZA"):
        fatto = json.load(gzip.open(F, "rt"))["fatto"]
        if (OGGI - dt.date.fromisoformat(fatto)).days < 7:
            return print("indice dei settori del", fatto, "ancora buono")
    da = f"{OGGI - dt.timedelta(days=365):%Y/%m/%d}"
    fs = [f for f in sorted(glob.glob("data/20*/*/*.json.gz")) if f[5:15] >= da]
    with Pool(os.cpu_count()) as p:
        righe = [x for o in p.imap(leggi, fs, 8) for x in o]
    # il codice fiscale dell'ente è negli avvisi solo da dicembre 2026: agli altri si dà quello dello stesso nome, così un ente non si conta due volte
    alias = {}
    for x in righe:
        if x["cf"]:
            alias.setdefault(x["nome"], x["cf"])
    for x in righe:
        x["cf"] = x["cf"] or alias.get(x["nome"]) or x["nome"]
    visti, enti, esiti, per_ente = {}, {s: {} for s in S.ATTIVI}, {s: [] for s in S.ATTIVI}, {}
    for x in righe:
        if x["k"] == "B":
            per_ente.setdefault((x["cf"], x["sp"][0]), []).append(x)
            continue
        if x["cig"] in visti:             # stesso CIG in più avvisi (affidamento e poi esito): si conta una volta
            continue
        visti[x["cig"]] = 1
        for sp in x["sp"]:
            per_ente.setdefault((x["cf"], sp), []).append(x)
        rb = g.ribasso({"valore": x["v"], "vincente": x["w"]}) if x["k"] == "R" else None
        if x["k"] == "R" and x["chi"]:
            esiti[x["s"]].append({"cig": x["cig"], "g": x["g"], "ente": x["ente"], "cf": x["cf"], "reg": x["reg"], "sp": x["sp"], "t": x["t"][:200],
                                  "v": x["v"], "rb": rb, "chi": x["chi"], "nat": x["nat"]})
        if x["chi"]:
            e = enti[x["s"]].setdefault(x["cf"], {"nome": x["ente"], "reg": Counter(), "n": 0, "val": 0, "sp": Counter(), "chi": Counter(), "ult": []})
            e["n"] += 1
            e["val"] += x["v"] or 0
            e["reg"].update(x["reg"][:1])
            e["sp"].update(x["sp"])
            e["chi"].update(x["chi"][:1])
            e["ult"].append([x["g"], x["t"][:140], x["chi"][0], x["v"], x["sp"], x["k"]])
    for s in S.ATTIVI:
        for cf, e in enti[s].items():
            e["reg"] = e["reg"].most_common(1)[0][0] if e["reg"] else None
            e["sp"], e["diversi"], e["chi"] = dict(e["sp"]), len(e["chi"]), e["chi"].most_common(3)
            e["ult"] = sorted(e["ult"], key=lambda r: r[0], reverse=True)[:6]
            e["val"] = round(e["val"])
        enti[s] = {cf: e for cf, e in enti[s].items() if e["n"] >= 2}
    # contratti che finiscono: non si segnala se lo stesso ente ha già pubblicato qualcosa della stessa specialità che va oltre
    lim, scadono = str(OGGI + dt.timedelta(days=185)), []
    for x in righe:
        if x["k"] == "B" or not x["fine"] or not str(OGGI) <= x["fine"] <= lim or not x["chi"] or (x["v"] or 0) < 1000 or not x["reg"] \
                or (x["nat"] or "").lower() != "servizi" or not RICORRE.search(x["t"]) or UNICO.search(x["t"]):
            continue
        if any(y["cig"] != x["cig"] and ((y["fine"] or "") > x["fine"] or (y["k"] == "B" and y["g"] > x["g"])) for sp in x["sp"] for y in per_ente.get((x["cf"], sp), [])):
            continue
        if visti.get(x["cig"]) == 2:
            continue
        visti[x["cig"]] = 2
        scadono.append({k: x[k] for k in ("cig", "g", "ente", "cf", "reg", "sp", "t", "v", "chi", "fine")})
    json.dump({"fatto": str(OGGI), "giorni": len(fs), "alias": alias, "enti": enti, "esiti": esiti, "scadono": sorted(scadono, key=lambda x: (x["fine"], -(x["v"] or 0)))},
              gzip.open(F, "wt", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("indice dei settori:", {s: (len(enti[s]), "enti", len(esiti[s]), "esiti") for s in S.ATTIVI}, len(scadono), "contratti in scadenza")


if __name__ == "__main__":
    main()
