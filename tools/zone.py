"""Zone da leggere per intero, dagli iscritti veri (Brevo) dei settori "Servizi tecnici" e "Impianti e manutenzioni".

Chi si iscrive non va più aggiunto a mano: la notte stessa le gare della sua regione entrano nella lettura completa.
Il repository è pubblico: qui si scrivono solo settore e regione, mai email, professione o numero di iscritti.
"""
import json, os, re, sys
sys.path.insert(0, "pipeline")
import garapronta as g, settori as S

F = "pipeline/zone.json"


def zone(utenti):
    out = set()
    for u in utenti:
        if u["settore"] in S.ATTIVI and "+test" not in u["email"]:
            out |= {(u["settore"], r) for r in g.regioni_di(u) if r in set(g.NUTS_REGIONE.values())}      # "Tutta Italia" non basta: sarebbero migliaia di gare
    return sorted(out)


if __name__ == "__main__":
    key = os.environ.get("BREVO_API_KEY")
    if not key:
        sys.exit("Manca BREVO_API_KEY: zone lasciate come sono")
    Z = zone(g.iscritti(key, os.environ.get("BREVO_LIST_ID", "5")))
    json.dump({"nota": "Settori e regioni da leggere per intero ogni notte (tools/zone.py)", "zone": [{"settore": s, "regione": r} for s, r in Z]}, open(F, "w"), ensure_ascii=False, indent=1)
    print("Zone da leggere:", len(Z))
