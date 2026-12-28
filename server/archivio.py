"""ARCHIVIO PRIVATO DELLE DITTE (28/12/2026). Gira SOLO sul server Aruba: nel repository, che è pubblico, c'è il programma, mai un dato.

- Ogni ditta è un file cifrato (AES via Fernet) con un nome casuale: dal nome non si capisce chi è.
- La chiave sta in un file a parte, leggibile solo dall'utente "gparchivio".
- Il registro scrive quando e cosa è successo (creata, letta, cambiata, cancellata), mai i dati.
- Ogni notte una copia, se ne tengono 14. Cancellare una ditta la toglie anche da tutte le copie.
- Non si conservano: condanne, posizione fiscale e contributiva, conflitti di interesse, prezzi. Li dichiara il titolare, gara per gara.
- Quello che finisce nel registro di GitHub sono solo conteggi e ok/non ok: comando `stato`.

Uso: archivio.py prepara | salva FILE.json | elenco | cancella ID | copia | verifica | prova | stato
"""
import datetime as dt, json, os, re, secrets, shutil, sys, tempfile
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken

BASE = Path(os.environ.get("GP_ARCHIVIO", "/var/lib/gparchivio"))
CHIAVE = Path(os.environ.get("GP_CHIAVE", "/etc/gparchivio/chiave"))
COPIE_TENUTE = 14
CLASSI = {"I": 258_000, "II": 516_000, "III": 1_033_000, "III-BIS": 1_500_000, "IV": 2_582_000, "IV-BIS": 3_500_000, "V": 5_165_000, "VI": 10_329_000, "VII": 15_494_000, "VIII": None}
RUOLI = ("titolare", "legale rappresentante", "procuratore", "direttore tecnico")
VIETATI = re.compile(r"condann|reat[oi]|penal|casellario|debit[oi]_fisc|conflitto|ribasso|prezz|iban|password|salute|sindacat", re.I)

# campo: (tipo, obbligatorio). I tipi sono in _tipo()
AZIENDA = {"nome": ("testo", 1), "forma": ("testo", 1), "piva": ("piva", 1), "cf": ("cf", 1), "sede": ("testo", 1), "sede_operativa": ("testo", 0), "pec": ("mail", 1),
           "email": ("mail", 1), "telefono": ("testo", 1), "cciaa": ("testo", 1), "rea": ("testo", 1), "ateco": ("testo", 0), "inps": ("testo", 0), "inail": ("testo", 0),
           "cassa_edile": ("testo", 0), "ccnl": ("testo", 0), "dipendenti": ("numero", 0), "dimensione": ("dimensione", 0)}
PERSONA = {"nome": ("testo", 1), "ruoli": ("ruoli", 1), "nato_a": ("testo", 1), "nato_il": ("data", 1), "cf": ("cf", 1), "residenza": ("testo", 1)}
SOA = {"numero": ("testo", 1), "organismo": ("testo", 1), "rilasciata": ("data", 1), "scade": ("data", 1), "categorie": ("categorie", 1)}
DOCUMENTO = {"tipo": ("testo", 1), "numero": ("testo", 0), "ente": ("testo", 0), "rilasciato": ("data", 0), "scade": ("data", 0), "note": ("testo", 0)}
LAVORO = {"oggetto": ("testo", 1), "committente": ("testo", 1), "categoria": ("categoria", 1), "importo": ("numero", 1), "dal": ("data", 1), "al": ("data", 0)}


class Errore(Exception):
    """Messaggi che indicano il CAMPO sbagliato, mai il valore."""


def piva_ok(p):
    if not re.fullmatch(r"\d{11}", p) or p == "0" * 11:
        return False
    s = sum(int(c) if i % 2 == 0 else sum(divmod(2 * int(c), 10)) for i, c in enumerate(p[:10]))
    return (10 - s % 10) % 10 == int(p[10])


def cf_ok(c):
    if re.fullmatch(r"\d{11}", c):
        return piva_ok(c)
    if not re.fullmatch(r"[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-EHLMPRST][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]", c):
        return False
    disp = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ", [1, 0, 5, 7, 9, 13, 15, 17, 19, 21] + [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23]))
    pari = {**{str(i): i for i in range(10)}, **{chr(65 + i): i for i in range(26)}}
    return chr(65 + sum(disp[x] if i % 2 == 0 else pari[x] for i, x in enumerate(c[:15])) % 26) == c[15]


def _data(v, dove):
    try:
        return dt.date.fromisoformat(v)
    except (TypeError, ValueError):
        raise Errore(f"{dove}: data non valida (serve AAAA-MM-GG)")


def _tipo(t, v, dove, prova):
    if t in ("testo", "mail", "piva", "cf", "categoria", "dimensione"):
        if not isinstance(v, str) or not v.strip() or len(v) > 300 or re.search(r"[\x00-\x1f<>]", v):
            raise Errore(f"{dove}: testo vuoto, troppo lungo o con caratteri non ammessi")
    if t == "mail" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s.]{2,}", v):
        raise Errore(f"{dove}: indirizzo non valido")
    if t == "piva" and not prova and not piva_ok(v):
        raise Errore(f"{dove}: partita IVA non valida")
    if t == "cf" and not prova and not cf_ok(v):
        raise Errore(f"{dove}: codice fiscale non valido")
    if t == "categoria" and not re.fullmatch(r"O[GS]\d{1,2}(-[AB])?", v):
        raise Errore(f"{dove}: categoria non valida (es. OG1, OS18-A)")
    if t == "dimensione" and v not in ("micro", "piccola", "media", "grande"):
        raise Errore(f"{dove}: micro, piccola, media o grande")
    if t == "numero" and (isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v < 1e11):
        raise Errore(f"{dove}: numero non valido")
    if t == "data":
        _data(v, dove)
    if t == "ruoli" and (not isinstance(v, list) or not v or any(r not in RUOLI for r in v)):
        raise Errore(f"{dove}: ruoli ammessi: {', '.join(RUOLI)}")
    if t == "categorie":
        if not isinstance(v, dict) or not v:
            raise Errore(f"{dove}: serve almeno una categoria")
        for c, k in v.items():
            _tipo("categoria", c, dove, prova)
            if k not in CLASSI:
                raise Errore(f"{dove}: classifica non valida")


def _scheda(schema, d, dove, prova):
    if not isinstance(d, dict):
        raise Errore(f"{dove}: formato non valido")
    for k in d:
        if k not in schema:
            raise Errore(f"{dove}: campo non previsto" + (" (dato che non conserviamo)" if VIETATI.search(k) else ""))
    for k, (t, serve) in schema.items():
        if d.get(k) in (None, ""):
            if serve:
                raise Errore(f"{dove}.{k}: manca")
        else:
            _tipo(t, d[k], f"{dove}.{k}", prova)


def controlla(d):
    """Accetta solo i campi previsti. Ritorna i dati o alza Errore col nome del campo."""
    ammessi = {"prova", "azienda", "persone", "soa", "documenti", "fatturato", "lavori", "white_list", "patente"}
    if not isinstance(d, dict) or set(d) - ammessi:
        raise Errore("campi non previsti nella scheda")
    prova = d.get("prova") is True
    _scheda(AZIENDA, d.get("azienda") or {}, "azienda", prova)
    P = d.get("persone") or []
    for i, p in enumerate(P):
        _scheda(PERSONA, p, f"persone[{i}]", prova)
    if not any({"titolare", "legale rappresentante", "procuratore"} & set(p["ruoli"]) for p in P):
        raise Errore("persone: manca chi firma (titolare, legale rappresentante o procuratore)")
    if d.get("soa"):
        _scheda(SOA, d["soa"], "soa", prova)
        if d["soa"]["scade"] <= d["soa"]["rilasciata"]:
            raise Errore("soa.scade: viene prima del rilascio")
    for nome, sch in (("documenti", DOCUMENTO), ("lavori", LAVORO)):
        for i, x in enumerate(d.get(nome) or []):
            _scheda(sch, x, f"{nome}[{i}]", prova)
    for k in ("white_list", "patente"):
        if d.get(k):
            _scheda(DOCUMENTO, d[k], k, prova)
    F = d.get("fatturato") or {}
    if not isinstance(F, dict):
        raise Errore("fatturato: formato non valido")
    for anno, v in F.items():
        if not re.fullmatch(r"20\d\d", anno):
            raise Errore("fatturato: anno non valido")
        _tipo("numero", v, "fatturato", prova)
    return d


# ------------------------------------------------------------------ archivio
def _id_ok(i):
    if not re.fullmatch(r"[0-9a-f]{24}", i or ""):
        raise Errore("codice ditta non valido")
    return i


def _scrivi(p, b):
    """Scrittura che non lascia mai un file a metà."""
    fd, t = tempfile.mkstemp(dir=p.parent, prefix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(b); f.flush(); os.fsync(f.fileno())
        os.chmod(t, 0o600); os.replace(t, p)
    except BaseException:
        if os.path.exists(t):
            os.unlink(t)
        raise


class Archivio:
    def __init__(self, base=BASE, chiave=CHIAVE):
        self.base, self.f_chiave = Path(base), Path(chiave)
        self.ditte, self.copie, self.reg = self.base / "ditte", self.base / "copie", self.base / "registro.log"

    def prepara(self):
        for d in (self.base, self.ditte, self.copie):
            d.mkdir(parents=True, exist_ok=True); os.chmod(d, 0o700)
        if not self.f_chiave.exists():
            if any(self.ditte.glob("*.gp")):
                raise Errore("ci sono ditte ma manca la chiave: non ne creo un'altra, i dati non si aprirebbero più")
            _scrivi(self.f_chiave, Fernet.generate_key())
        return self

    @property
    def _f(self):
        return Fernet(self.f_chiave.read_bytes())

    def _nota(self, cosa, i):
        with open(self.reg, "a") as f:
            f.write(f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ} {cosa} {i}\n")
        os.chmod(self.reg, 0o600)

    def _apri(self, p):
        x = json.loads(self._f.decrypt(p.read_bytes()))
        if x["id"] != p.stem:
            raise Errore("file scambiato con quello di un'altra ditta")
        return x

    def salva(self, dati, i=None):
        controlla(dati)
        nuova = i is None
        if nuova:
            for p in self.ditte.glob("*.gp"):
                if self._apri(p)["dati"]["azienda"]["piva"] == dati["azienda"]["piva"]:
                    raise Errore("questa partita IVA è già in archivio: si aggiorna, non si crea due volte")
            i = secrets.token_hex(12)
        p = self.ditte / f"{_id_ok(i)}.gp"
        if not nuova and not p.exists():
            raise Errore("ditta non trovata")
        ora = f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ}"
        _scrivi(p, self._f.encrypt(json.dumps({"id": i, "aggiornata": ora, "dati": dati}, ensure_ascii=False).encode()))
        self._nota("creata" if nuova else "cambiata", i)
        return i

    def leggi(self, i, motivo="lettura"):
        p = self.ditte / f"{_id_ok(i)}.gp"
        if not p.exists():
            raise Errore("ditta non trovata")
        x = self._apri(p)
        self._nota("letta:" + re.sub(r"\W+", "-", motivo)[:40], i)
        return x["dati"]

    def elenco(self):
        return sorted(p.stem for p in self.ditte.glob("*.gp"))

    def cancella(self, i):
        n = 0
        for p in [self.ditte / f"{_id_ok(i)}.gp", *self.copie.glob(f"*/{i}.gp")]:
            if p.exists():
                p.unlink(); n += 1
        self._nota("cancellata", i)
        return n

    def copia(self, giorno=None):
        d = self.copie / (giorno or f"{dt.date.today():%Y-%m-%d}")
        t = self.copie / f".{d.name}.tmp"
        shutil.rmtree(t, ignore_errors=True); t.mkdir(mode=0o700)
        for p in self.ditte.glob("*.gp"):
            self._apri(p)                                   # una copia illeggibile non serve: meglio saperlo subito
            shutil.copy2(p, t / p.name)
        shutil.rmtree(d, ignore_errors=True); t.rename(d)
        for v in sorted(x for x in self.copie.iterdir() if re.fullmatch(r"\d{4}-\d\d-\d\d", x.name))[:-COPIE_TENUTE]:
            shutil.rmtree(v)
        return d

    def ripristina(self, i, giorno):
        s = self.copie / giorno / f"{_id_ok(i)}.gp"
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", giorno) or not s.exists():
            raise Errore("copia non trovata")
        self._apri(s); _scrivi(self.ditte / s.name, s.read_bytes()); self._nota("ripristinata", i)

    def verifica(self):
        """Solo conteggi e sì/no: può finire in un registro pubblico."""
        rotte = 0
        for p in self.ditte.glob("*.gp"):
            try:
                self._apri(p)
            except (InvalidToken, Errore, ValueError, KeyError):
                rotte += 1
        privati = all((x.stat().st_mode & 0o077) == 0 for x in [self.f_chiave, self.base, self.ditte, self.copie, *self.ditte.glob("*.gp")])
        giorni = sorted(x.name for x in self.copie.iterdir() if x.name[0] != ".")
        return {"ditte": len(self.elenco()), "illeggibili": rotte, "permessi_ok": privati, "copie": len(giorni), "ultima_copia": giorni[-1] if giorni else None}


# ------------------------------------------------------------------ quello che serve alla busta
def in_scadenza(d, al):
    """Cosa è scaduto o scade entro la data `al` (scadenza dell'offerta)."""
    x = [("Attestazione SOA", d["soa"]["scade"])] if d.get("soa") else []
    x += [(q["tipo"], q["scade"]) for q in [*(d.get("documenti") or []), d.get("white_list") or {}, d.get("patente") or {}] if q.get("scade")]
    return [(t, s) for t, s in x if s < al]


def cifra_affari(d, anni=None, migliori=None):
    v = [x for a, x in sorted((d.get("fatturato") or {}).items()) if not anni or a in anni]
    return sum(sorted(v, reverse=True)[:migliori] if migliori else v)


def per_busta(d):
    """I dati nella forma che usa tools/busta.py."""
    a = d["azienda"]
    p = next(x for x in d["persone"] if {"titolare", "legale rappresentante", "procuratore"} & set(x["ruoli"]))
    g = lambda s: "/".join(reversed(s.split("-")))
    return {"nome": a["nome"], "forma": a["forma"], "sede": a["sede"], "sede_op": a.get("sede_operativa") or "Uguale alla sede legale",
            "cf_piva": f"C.F. e P. IVA {a['piva']}" if a["piva"] == a["cf"] else f"C.F. {a['cf']} / P. IVA {a['piva']}", "pec": a["pec"], "contatti": f"{a['telefono']} / {a['email']}",
            "cciaa": f"REA {a['rea']}, Camera di Commercio {a['cciaa']}",
            "firma": {"nome": p["nome"], "nato": f"{p['nato_a']} / {g(p['nato_il'])}", "cf": p["cf"], "residenza": p["residenza"],
                      "qualifica": next(r for r in p["ruoli"] if r != "direttore tecnico")}}


CHIEDERE = {"azienda": ["forma", "sede", "pec", "email", "telefono", "cciaa", "rea"], "persone": ["nome", "ruoli", "nato_a", "nato_il", "cf", "residenza"]}


def da_pubblico(piva, x):
    """Iscrizione con la sola partita IVA: quello che è già pubblico negli archivi ANAC (voce di g/imp/NNN.json) diventa una scheda
    già riempita. Ritorna (scheda parziale, campi che l'impresa deve ancora scrivere). Niente è inventato: quello che manca resta vuoto."""
    cl = lambda c: re.sub(r"[\s-]?BIS", "-BIS", (c or "").upper().strip())
    d = {"azienda": {"nome": (x.get("nome") or "").strip(), "piva": piva, "cf": piva}, "persone": [], "lavori": []}
    a, cat = x.get("att") or {}, {re.sub(r"\s", "", c): cl(k) for c, k in x.get("soa") or [] if cl(k) in CLASSI}
    if cat:
        # la scadenza che conta è la più vicina tra verifica triennale e validità di cinque anni
        scad = min([s for s in (a.get("s3"), a.get("s5")) if s and s >= str(dt.date.today())] or [a.get("s5") or ""])
        d["soa"] = {"numero": a.get("n") or "", "organismo": a.get("org") or "", "rilasciata": a.get("ril") or "", "scade": scad, "categorie": cat}
    for l in ((x.get("vinte") or {}).get("ultime") or []):
        if l.get("i") and l.get("d") and l.get("t") != "aq":
            d["lavori"].append({"oggetto": (l.get("o") or "")[:300], "committente": (l.get("e") or "")[:300], "importo": l["i"], "al": l["d"], "in_raggruppamento": l.get("t") == "rti"})
    manca = [f"azienda.{k}" for k in CHIEDERE["azienda"]] + [f"chi firma: {k}" for k in CHIEDERE["persone"]]
    manca += [f"soa.{k}" for k in ("numero", "organismo", "rilasciata", "scade") if "soa" in d and not d["soa"][k]]
    return d, manca


ESEMPIO = {"prova": True,
    "azienda": {"nome": "Costruzioni Esempio S.r.l.", "forma": "Società a responsabilità limitata", "piva": "00000000000", "cf": "00000000000", "sede": "Via dell’Esempio n. 1, 67051 Avezzano (AQ)",
                "pec": "costruzioni.esempio@pec.example", "email": "info@costruzioniesempio.example", "telefono": "0863 000000", "cciaa": "Gran Sasso d’Italia", "rea": "AQ-000000",
                "ccnl": "Edilizia industria", "dipendenti": 24, "dimensione": "piccola"},
    "persone": [{"nome": "Mario Esempio", "ruoli": ["legale rappresentante", "direttore tecnico"], "nato_a": "Avezzano (AQ)", "nato_il": "1970-01-01", "cf": "XXXXXX00X00X000X", "residenza": "Via dell’Esempio n. 2, 67051 Avezzano (AQ)"}],
    "soa": {"numero": "00000/00/00", "organismo": "SOA Esempio S.p.A.", "rilasciata": "2025-03-10", "scade": "2030-03-09", "categorie": {"OG1": "IV", "OG3": "II"}},
    "documenti": [{"tipo": "ISO 9001", "numero": "0000", "ente": "Ente Esempio", "scade": "2027-05-31"}],
    "white_list": {"tipo": "White list", "ente": "Prefettura dell’Aquila", "scade": "2027-09-30"},
    "fatturato": {"2021": 1900000, "2022": 2300000, "2023": 2750000, "2024": 2600000, "2025": 3100000},
    "lavori": [{"oggetto": "Ristrutturazione di una scuola (esempio)", "committente": "Comune di Esempio", "categoria": "OG1", "importo": 850000, "dal": "2023-04-01", "al": "2024-06-30"}]}


def prova(base):
    """Prova completa su una cartella usa e getta, con la ditta inventata. Ritorna {controllo: riuscito}."""
    E, a = {}, Archivio(Path(base) / "arch", Path(base) / "chiave").prepara()
    def rifiuta(f):
        try:
            f(); return False
        except (Errore, InvalidToken):
            return True
    i = a.salva(ESEMPIO)
    grezzo = (a.ditte / f"{i}.gp").read_bytes()
    E["riletta uguale"] = a.leggi(i, "prova") == ESEMPIO
    E["sul disco non si legge niente"] = b"Esempio" not in grezzo and b"00000000000" not in grezzo
    E["doppione rifiutato"] = rifiuta(lambda: a.salva(ESEMPIO))
    con = lambda **k: json.loads(json.dumps({**ESEMPIO, **k}))
    for nome, d in {"campo delicato rifiutato": con(azienda={**ESEMPIO["azienda"], "condanne": "no"}), "campo ignoto rifiutato": con(altro=1), "partita IVA sbagliata rifiutata": con(prova=False),
                    "classifica sbagliata rifiutata": con(soa={**ESEMPIO["soa"], "categorie": {"OG1": "IX"}}), "data sbagliata rifiutata": con(soa={**ESEMPIO["soa"], "scade": "2030-02-31"}), "senza firmatario rifiutata": con(persone=[])}.items():
        E[nome] = rifiuta(lambda: controlla(d))
    a.copia("2026-01-01")
    mod = con(azienda={**ESEMPIO["azienda"], "telefono": "0863 111111"}); a.salva(mod, i)
    E["aggiornata"] = a.leggi(i)["azienda"]["telefono"] == "0863 111111"
    a.ripristina(i, "2026-01-01"); E["ripristinata dalla copia"] = a.leggi(i) == ESEMPIO
    for g in range(2, 20):
        a.copia(f"2026-01-{g:02d}")
    E["tiene 14 copie"] = len(list(a.copie.iterdir())) == COPIE_TENUTE
    altro = Archivio(a.base, Path(base) / "altra"); _scrivi(altro.f_chiave, Fernet.generate_key())
    E["con un'altra chiave non si apre"] = rifiuta(lambda: altro.leggi(i))
    p = a.ditte / f"{i}.gp"; b = bytearray(p.read_bytes()); b[60] ^= 1; p.write_bytes(bytes(b))
    E["file manomesso scoperto"] = a.verifica()["illeggibili"] == 1; p.write_bytes(grezzo)
    E["percorso furbo rifiutato"] = rifiuta(lambda: a.leggi("../../chiave"))
    E["permessi"] = a.verifica()["permessi_ok"]
    E["registro senza dati"] = "Esempio" not in a.reg.read_text()
    E["scadenze"] = in_scadenza(ESEMPIO, "2027-06-15") == [("ISO 9001", "2027-05-31")]
    E["fatturato"] = cifra_affari(ESEMPIO) == 12650000 and cifra_affari(ESEMPIO, migliori=3) == 8450000
    a.cancella(i); E["cancellata anche dalle copie"] = not list(a.base.rglob("*.gp"))
    return E


def main(v):
    a = Archivio()
    c = v[0] if v else "stato"
    if c == "prepara":
        a.prepara(); print("pronto")
    elif c == "salva":
        print(a.salva(json.load(open(v[1])), v[2] if len(v) > 2 else None))
    elif c == "elenco":
        print("\n".join(a.elenco()))
    elif c == "cancella":
        print("file tolti:", a.cancella(v[1]))
    elif c == "copia":
        a.copia(); print("copia fatta")
    elif c == "prova":
        with tempfile.TemporaryDirectory() as t:
            E = prova(t)
        print(json.dumps(E, ensure_ascii=False)); sys.exit(not all(E.values()))
    elif c in ("stato", "verifica"):
        s = a.verifica(); print(json.dumps(s)); sys.exit(bool(s["illeggibili"]) or not s["permessi_ok"])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Errore as e:
        sys.exit(f"Errore: {e}")
