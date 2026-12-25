"""Prova dei lettori su un campione di gare vere, senza toccare l'archivio: copia di lavoro in /tmp/prova.
Uso: prova_copertura.py PARTE TOTALE   (legge richieste/prova_copertura.txt, righe "GG/MM/AAAA CIG"; scrive diag/prova_copertura_PARTE.json)"""
import collections, gzip, json, os, re, subprocess, sys
parte, tot = int(sys.argv[1]), int(sys.argv[2])
R = [l.split()[:2] for l in open("richieste/prova_copertura.txt") if re.match(r"\d\d/\d\d/\d{4} [A-Z0-9]{10}\b", l)][parte::tot]
per = collections.defaultdict(list)
for d, c in R:
    per[d].append(c)
W = "/tmp/prova"
os.makedirs(W, exist_ok=True)
for x in ("pipeline", "tools", "data", "indici", "diag"):
    if not os.path.exists(f"{W}/{x}"):
        os.symlink(os.path.abspath(x), f"{W}/{x}")
out = []
for d, cc in sorted(per.items()):
    g, m, a = d.split("/")
    try:
        r = subprocess.run([sys.executable, "pipeline/documenti.py"], cwd=W, env={**os.environ, "DATA": d, "SOLO_CIG": ",".join(cc)}, timeout=5400, capture_output=True, text=True)
        print(d, r.stdout[-2500:], r.stderr[-1500:], flush=True)
    except subprocess.TimeoutExpired:
        print(d, "tempo finito", flush=True)
    f = f"{W}/testi/{a}/{m}/{g}/rapporto.json"
    if os.path.exists(f):
        for x in json.load(open(f)):
            if x["cig"] in cc:
                t = f"{W}/testi/{a}/{m}/{g}/{x['cig']}/testi.json.gz"
                nomi, cita = [], None
                if os.path.exists(t):
                    D = json.load(gzip.open(t, "rt"))
                    nomi, cita = [y.get("nome", "")[-70:] for y in D][:14], any(x["cig"] in (y.get("testo") or "") for y in D)
                x.update(giorno=d, nomi=nomi, cita_cig=cita)
                out.append(x)
    json.dump(out, open(f"diag/prova_copertura_{parte}.json", "w"), ensure_ascii=False, indent=0)
