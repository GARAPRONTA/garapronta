"""Scarica una volta sola, presentandosi come GaraPronta, i moduli pubblici scritti in richieste/originali.txt ("CIG indirizzo", uno per riga).
Se il portale risponde con un blocco o una verifica non si insiste: in originali/<CIG>/esito.txt resta scritto che cosa ha risposto."""
import os, re, sys, time, urllib.parse
sys.path.insert(0, "pipeline")
import documenti as D

for r in open("richieste/originali.txt", encoding="utf-8"):
    m = re.match(r"^([A-Z0-9]{10}) (https://\S+)$", r.strip())
    if not m:
        continue
    cig, u = m.groups()
    d = f"originali/{cig}"
    os.makedirs(d, exist_ok=True)
    try:
        st, hd, b, fin = D._get(u)
        nome = re.sub(r"[^\w.() -]+", "_", urllib.parse.unquote(u.split("?")[0].split("/")[-1]))[-120:]
        nm = re.search(r"[?&]filename=([A-Za-z0-9+/=%]+)", u)          # TuttoGare/ASMECOMM: il nome sta nell'indirizzo, in base64
        if nm:
            import base64
            nome = re.sub(r"[^\w.() -]+", "_", base64.b64decode(urllib.parse.unquote(nm[1])).decode("utf-8", "ignore"))[-120:]
        buono = st == 200 and b and b"<html" not in b[:600].lower()
        if buono:
            open(f"{d}/{nome}", "wb").write(b)
        t = "" if buono else re.sub(r"\s+", " ", re.sub(rb"<[^>]+>", b" ", b or b"").decode("utf-8", "ignore"))[:300]
        riga = f"{nome}: http {st}, {len(b or b'')} byte, {'salvato' if buono else 'NON salvato'} {t}"
    except Exception as e:
        riga = f"{u}: {e!r}"[:300]
    print(riga)
    open(f"{d}/esito.txt", "a", encoding="utf-8").write(riga + "\n")
    time.sleep(5)
