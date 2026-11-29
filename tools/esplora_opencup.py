"""Esplora gli open data OpenCUP (CC-BY), file per area geografica: link, data di aggiornamento,
colonne, nature, date, classificazioni. Scarica solo il file più piccolo (Isole). Scrive docs/diag/opencup.txt."""
import os
import re
import traceback
import urllib.parse
import urllib.request
import zipfile

import duckdb

UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) open data OpenCUP"}
out = []
os.makedirs("/tmp/oc", exist_ok=True)
os.makedirs("docs/diag", exist_ok=True)


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    out.append(s)
    open("docs/diag/opencup.txt", "w").write("\n".join(out))


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def scarica(u, nome):
    p = f"/tmp/oc/{nome}"
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=900) as r, open(p, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    log("SCARICATO", nome, os.path.getsize(p))
    return p


for ar in ["isole", "nord-est", "nord-ovest", "centro", "sud", "complessivo"]:
    try:
        u = f"https://www.opencup.gov.it/portale/web/opencup/dettaglio-opendata-{ar}"
        t = get(u).decode("utf-8", "replace")
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", t, flags=re.S)))
        m = re.search(r"Dati aggiornati al:?\s*([\d-]{10})", txt)
        log("AREA", ar, "aggiornati al", m.group(1) if m else "?")
        for l in sorted(set(re.findall(r'''href=["']([^"']+\.zip[^"']*)["']''', t))):
            zu = urllib.parse.urljoin(u, l.replace("&amp;", "&"))
            log("   ZIP", zu)
            if ar != "isole" or "Csv" not in l:
                continue
            p = scarica(zu, "isole.zip")
            z = zipfile.ZipFile(p)
            for zi in z.infolist():
                log("   FILE", zi.filename, zi.file_size)
            n = [x for x in z.namelist() if x.lower().endswith(".csv")][0]
            z.extract(n, "/tmp/oc")
            f = f"/tmp/oc/{n}"
            con = duckdb.connect()
            T = f"read_csv('{f}', delim=';', header=true, all_varchar=true, ignore_errors=true, quote='\"', strict_mode=false)"
            cols = [d[0] for d in con.execute(f"SELECT * FROM {T} LIMIT 1").description]
            log("   COLONNE", cols)
            q = lambda sql: con.execute(sql.replace("{T}", T)).fetchall()
            log("   righe", q("SELECT count(*) FROM {T}"))
            for r in q("SELECT * FROM {T} WHERE CODICE_NATURA_INTERVENTO = '03' LIMIT 3"):
                log("   ESEMPIO LAVORI", " | ".join(f"{a}={b}" for a, b in zip(cols, r) if b and b not in ("DATO NON PRESENTE", "**********")))
            for c in ("NATURA_INTERVENTO", "STATO_PROGETTO", "TIPOLOGIA_INTERVENTO", "SETTORE_INTERVENTO", "SOTTOSETTORE_INTERVENTO",
                      "CATEGORIA_INTERVENTO", "STRUMENTO_PROGRAMMAZIONE", "ANNO_DECISIONE"):
                if c in cols:
                    w = "" if c == "NATURA_INTERVENTO" else "WHERE CODICE_NATURA_INTERVENTO = '03'"
                    log(f"   VALORI {c}", q(f'SELECT "{c}", count(*) FROM {{T}} {w} GROUP BY 1 ORDER BY 2 DESC LIMIT 60'))
            for c in cols:
                if "DATA" in c:
                    log(f"   DATE {c}", q(f'SELECT "{c}" FROM {{T}} WHERE "{c}" IS NOT NULL LIMIT 3'),
                        q(f'''SELECT count(*) FROM {{T}} WHERE CODICE_NATURA_INTERVENTO='03' AND "{c}" ILIKE '%2026%' '''))
            if "DATA_GENERAZIONE_CUP" in cols:
                log("   lavori per anno generazione", q('''SELECT right(DATA_GENERAZIONE_CUP, 4) a, count(*), count(*) FILTER (WHERE STATO_PROGETTO='ATTIVO')
                    FROM {T} WHERE CODICE_NATURA_INTERVENTO='03' GROUP BY 1 ORDER BY 1 DESC LIMIT 8'''))
    except Exception:
        log("ERRORE", ar, traceback.format_exc()[-1500:])
