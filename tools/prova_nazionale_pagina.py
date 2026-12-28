"""Controlla che la pagina (prova-busta/nazionale.js) compili la domanda del modello nazionale ESATTAMENTE come tools/modello_nazionale.py:
stessi testi, stessi colori, stesse barrature, paragrafo per paragrafo, su Fondi e Castilenti con più combinazioni di scelte."""
import base64, json, os, subprocess, sys, time, zipfile, io
import docx
from docx.oxml.ns import qn
QUI = os.path.dirname(os.path.abspath(__file__)); RADICE = os.path.join(QUI, "..")
sys.path.insert(0, os.path.join(RADICE, "server")); sys.path.insert(0, QUI)
import archivio, modello_nazionale as MN
from playwright.sync_api import sync_playwright

SCELTE = {"prova": MN.SCELTE_PROVA,
          "niente deciso": {"forma": "singolo", "piu_forme": None, "ausiliaria_di_altri": None, "subappalto_pmi": None, "sopralluogo": None, "riduzioni": None, "garanzia": None, "bollo": None, "ccnl": None,
                            "l68": None, "ia_offerta": None, "ia_esecuzione": None, "white_list": None, "titolare_effettivo": None, "luogo": None, "data": None},
          "altre risposte": {"forma": "singolo", "lotto": "Lotto unico", "piu_forme": True, "ausiliaria_di_altri": True, "subappalto_pmi": "10", "sopralluogo": False, "riduzioni": ["10"], "garanzia": {"forma": "cauzione"},
                             "bollo": "01234567890123", "ccnl": "proprio", "l68": True, "ia_offerta": True, "ia_esecuzione": True, "white_list": "domanda", "titolare_effettivo": 2, "luogo": "Avezzano", "data": "20/01/2027"}}


def forma(file):
    """Per ogni paragrafo: i pezzi di testo con il loro aspetto (colore, giallo, barrato, grassetto aggiunto), uniti quando l'aspetto è uguale."""
    d, out = docx.Document(file), []
    for p in d.element.body.iter(qn("w:p")):
        riga = []
        for r in p.iter(qn("w:r")):
            t = "".join(x.text or "" for x in r.findall(qn("w:t")))
            if not t:
                continue
            pr = r.find(qn("w:rPr")); f = lambda n: pr is not None and pr.find(qn(n)) is not None
            c = pr.find(qn("w:color")).get(qn("w:val")) if f("w:color") else ""
            a = ("blu" if c == "1F4FD8" else "", "giallo" if f("w:highlight") else "", "barrato" if f("w:strike") else "")
            if riga and riga[-1][1] == a:
                riga[-1][0] += t
            else:
                riga.append([t, a])
        out.append(riga)
    return out


def main():
    srv = subprocess.Popen(["python3", "-m", "http.server", "8768", "-d", RADICE], stderr=subprocess.DEVNULL); time.sleep(1)
    D, errori = archivio.ESEMPIO, 0
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(); pg = b.new_page(); pg.goto("http://localhost:8768/prova-busta/nazionale-prova.html")
            for gara in ("fondi", "castilenti"):
                for nome, S in SCELTE.items():
                    src = os.path.join(RADICE, "prova-busta", "moduli", "nazionale", gara + ".docx")
                    R = MN.compila(src, "/tmp/naz_py.docx", D, S)
                    r = pg.evaluate("""async ([f,D,S])=>{const r=await bustaNazionale(f,D,S);const b=new Uint8Array(await r.blob.arrayBuffer());let s='';for(let i=0;i<b.length;i+=8192)s+=String.fromCharCode.apply(null,b.subarray(i,i+8192));return {b:btoa(s),rap:r.rap}}""",
                                    [f"moduli/nazionale/{gara}.docx", D, S])
                    js = f"/tmp/naz_js_{gara}_{nome.replace(' ', '_')}.docx"; open(js, "wb").write(base64.b64decode(r["b"]))
                    A, B = forma("/tmp/naz_py.docx"), forma(js)
                    diff = [(i, x, y) for i, (x, y) in enumerate(zip(A, B)) if x != y]
                    conta = lambda L: {k: sum(1 for q in L if q[0] == k) for k in ("blu", "scelta", "giallo", "disciplinare", "non riguarda", "resta", "assente")}
                    ok = not diff and len(A) == len(B) and conta(R) == conta(r["rap"]) and conta(R)["resta"] == 0
                    print(("OK   " if ok else "DIVERSO"), gara, "·", nome, conta(r["rap"]))
                    for i, x, y in diff[:4]:
                        print("   par.", i, "\n     programma:", x, "\n     pagina:   ", y)
                    errori += not ok
            b.close()
    finally:
        srv.terminate()
    sys.exit(1 if errori else 0)


if __name__ == "__main__":
    main()
