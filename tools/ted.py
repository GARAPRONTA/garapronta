"""Gazzetta ufficiale dell'Unione europea (TED): avvisi di gara italiani, dal servizio pubblico e gratuito
di ricerca dell'Ufficio pubblicazioni UE (nessuna chiave, nessun accesso riservato).
Uso: ted.py [AAAAMMGG inizio] [AAAAMMGG fine]   (vuoto = ultimi 4 giorni)
Salva data/ted/AAAA/MM/GG.json.gz (un file per giorno di pubblicazione)."""
import sys, json, gzip, re, time, os, urllib.request, urllib.error, datetime as dt, collections
URL = 'https://api.ted.europa.eu/v3/notices/search'
UA = 'GaraPronta/1.0 (+https://garapronta.github.io/garapronta/; garapronta@gmail.com)'
CAMPI = ['publication-number', 'publication-date', 'notice-type', 'notice-subtype', 'notice-title', 'procedure-identifier', 'notice-identifier',
         'procedure-type', 'buyer-name', 'buyer-identifier', 'buyer-city', 'title-proc', 'description-proc', 'internal-identifier-proc',
         'contract-nature-main-proc', 'main-classification-proc', 'estimated-value-proc', 'identifier-lot', 'internal-identifier-lot', 'title-lot',
         'description-lot', 'contract-nature-main-lot', 'main-classification-lot', 'estimated-value-lot', 'deadline-receipt-tender-date-lot',
         'deadline-receipt-tender-time-lot', 'deadline-receipt-request-date-lot', 'place-of-performance-subdiv-lot', 'place-of-performance-city-lot',
         'document-url-lot', 'submission-url-lot', 'change-notice-version-identifier', 'links']

def chiedi(corpo):
    for giro in range(5):
        r = urllib.request.Request(URL, json.dumps(corpo).encode(), {'Content-Type': 'application/json', 'Accept': 'application/json', 'User-Agent': UA})
        try:
            return json.load(urllib.request.urlopen(r, timeout=90)), None
        except urllib.error.HTTPError as e:
            t = e.read().decode('utf-8', 'replace')
            if e.code == 400: return None, t
            if e.code in (401, 403): raise SystemExit(f'TED ha risposto {e.code}: mi fermo. {t[:300]}')
            time.sleep(10 * (giro + 1))
        except OSError as e:
            time.sleep(10 * (giro + 1))
    raise SystemExit('TED non risponde')

def scarica(da, a):
    campi, avvisi, token = list(CAMPI), [], None
    q = f'(buyer-country=ITA) AND (publication-date>={da}) AND (publication-date<={a}) AND (form-type IN (competition planning)) SORT BY publication-number ASC'
    while True:
        c = {'query': q, 'fields': campi, 'limit': 100, 'scope': 'ALL', 'paginationMode': 'ITERATION', 'checkQuerySyntax': False}
        if token: c['iterationNextToken'] = token
        r, err = chiedi(c)
        if err:
            # un nome di campo non riconosciuto: lo tolgo e riprovo (il messaggio lo nomina)
            via = [x for x in campi if re.search(r"(?<![\w-])" + re.escape(x) + r"(?![\w-])", err[:400])]
            print('RISPOSTA 400:', err[:400])
            if not via or len(campi) < 8: raise SystemExit('richiesta non accettata')
            campi.remove(via[0]); continue
        avvisi += r.get('notices', []); token = r.get('iterationNextToken')
        if not r.get('notices') or not token: break
        time.sleep(1)
    print(da, a, 'avvisi', len(avvisi), 'totale dichiarato', r.get('totalNoticeCount'))
    if r.get('totalNoticeCount') and len(avvisi) < r['totalNoticeCount']: print('ATTENZIONE: elenco incompleto')
    return avvisi

if __name__ == '__main__':
    oggi = dt.date.today()
    da = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else (oggi - dt.timedelta(4)).strftime('%Y%m%d')
    a = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else oggi.strftime('%Y%m%d')
    g = collections.defaultdict(list); d0 = dt.datetime.strptime(da, '%Y%m%d').date(); fine = dt.datetime.strptime(a, '%Y%m%d').date()
    while d0 <= fine:
        d1 = min(d0 + dt.timedelta(9), fine)
        for n in scarica(d0.strftime('%Y%m%d'), d1.strftime('%Y%m%d')): g[str(n['publication-date'])[:10]].append(n)
        d0 = d1 + dt.timedelta(1)
    for k, v in g.items():
        p = f'data/ted/{k[:4]}/{k[5:7]}/{k[8:10]}.json.gz'; os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(gzip.compress(json.dumps(v, ensure_ascii=False).encode(), mtime=0))
    print('giorni', len(g), 'avvisi', sum(map(len, g.values())))
