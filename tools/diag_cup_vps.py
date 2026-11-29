"""Sul server: esistono i CIG 2026 su ANAC? Con quale percorso?"""
import urllib.request
B = "https://dati.anticorruzione.it/opendata/download/dataset"
UA = {"User-Agent": "GaraPronta/1.0 (garapronta@gmail.com) open data"}
out = []
for p in ("cig-2026/filesystem/cig_csv_2026_01.zip", "cig-2026/filesystem/cig_csv_2026_06.zip", "cig-2026/filesystem/cig_csv_2026_10.zip",
          "cig-2026/filesystem/cig_json_2026_01.zip", "cig/filesystem/cig_csv_2026_01.zip", "cig_2026/filesystem/cig_csv_2026_01.zip"):
    for ua in (UA, {"User-Agent": "Mozilla/5.0"}):
        try:
            req = urllib.request.Request(f"{B}/{p}", headers=ua, method="HEAD")
            with urllib.request.urlopen(req, timeout=60) as r:
                out.append(f"OK {p} {ua['User-Agent'][:9]} {r.status} {r.headers.get('Content-Length')}")
        except Exception as ex:
            out.append(f"NO {p} {ua['User-Agent'][:9]} {str(ex)[:80]}")
for u in ("https://dati.anticorruzione.it/opendata/dataset/cig-2026", "https://dati.anticorruzione.it/opendata/dataset/cig-2025"):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r:
            t = r.read().decode("utf-8", "replace")
        import re
        out.append(f"PAG {u}: {len(t)} " + " ".join(sorted(set(re.findall(r'cig_(?:csv|json)_20\d\d_\d\d\.zip', t)))[:30]))
    except Exception as ex:
        out.append(f"PAG {u} NO {ex}")
open("/opt/garapronta/diag_cup.txt", "w").write("\n".join(out))
print("\n".join(out))
