"""Rettifiche e avvisi successivi di una gara sulla Pubblicità Legale ANAC (PVL).

Scorre le pubblicazioni dal giorno del bando a oggi e prende ogni avviso che contiene il CIG ed è diverso da quello
originale (rettifiche, proroghe, avvisi di modifica). Ne salva il TESTO completo (tutti i campi del modulo ANAC,
con il nome del campo) come documento della gara, così il lettore lo legge insieme a bando e disciplinare.
Uso:  python3 tools/rettifiche_pvl.py CIG GG/MM/AAAA [--salva]
Con --salva aggiunge i documenti a testi/AAAA/MM/GG/CIG/testi.json.gz (tipo "rettifica"), senza toccare gli altri.
"""
import datetime as dt, gzip, json, os, re, sys
sys.path.insert(0, "pipeline")
import garapronta as g


def campi_testo(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from campi_testo(v, f"{path}.{k}" if path else k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from campi_testo(v, f"{path}[{i}]")
    elif isinstance(x, (str, int, float)) and str(x).strip() and not isinstance(x, bool):
        yield path, str(x).strip()


def avvisi(cig, dal):
    oggi = dt.date.today()
    d, out = dal, []
    while d <= oggi:
        try:
            for a in g.scarica(d.strftime("%d/%m/%Y")):
                if cig in json.dumps(a):
                    out.append((d, a))
        except Exception as e:
            print(f"{d}: errore {e!r}"[:160], file=sys.stderr)
        d += dt.timedelta(days=1)
    return out


def testo(d, a):
    righe = [f"AVVISO PUBBLICATO SULLA PUBBLICITÀ LEGALE ANAC IL {d:%d/%m/%Y}"]
    for p, v in campi_testo(a):
        if re.search(r"(^|\.)(id|uuid|hash|version|codiceFiscale|partitaIva)$", p, re.I):
            continue
        righe.append(f"{p}: {v}")
    return "\n".join(righe)


def main(cig, giorno, salva=False):
    gg, mm, aa = giorno.split("/")
    dal = dt.date(int(aa), int(mm), int(gg))
    trovati = avvisi(cig, dal)
    print(f"{cig}: {len(trovati)} avvisi PVL con questo CIG dal {giorno}")
    docs = []
    for d, a in trovati:
        tipo = " ".join(str(v) for p, v in campi_testo(a) if re.search(r"tipo|type|descrizione_avviso|codiceScheda|scheda", p, re.I))[:200]
        print(f"  {d}: {tipo}")
        if d == dal:
            continue          # l'avviso originale (bando) è già tra i documenti
        t = testo(d, a)
        docs.append({"nome": f"PVL ANAC - avviso del {d:%d-%m-%Y} (rettifica o modifica)", "tipo": "rettifica",
                     "testo": t, "caratteri": len(t)})
        print("   ", t[:1500].replace("\n", " | "))
    if salva and docs:
        f = f"testi/{aa}/{mm}/{gg}/{cig}/testi.json.gz"
        if os.path.exists(f):
            esistenti = json.load(gzip.open(f))
            nomi = {x.get("nome") for x in esistenti}
            nuovi = [x for x in docs if x["nome"] not in nomi]
            json.dump(esistenti + nuovi, gzip.open(f, "wt"), ensure_ascii=False)
            print(f"salvati {len(nuovi)} documenti di rettifica in {f}")
    return docs


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--salva" in sys.argv)
