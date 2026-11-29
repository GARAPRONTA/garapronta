"""Diagnosi: Roma SUAFF, cosa rispondono lotti e documenti."""
import sys, re, json
sys.path.insert(0, "/opt/garapronta")
import documenti
for cig, url in {'BDC97CD2BD': 'https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/57251', 'BD9179A197': 'https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/51390', 'BDD8E030BE': 'https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/58222'}.items():
    rid = re.search(r"/repository/(\d+)", url).group(1)
    b = f"https://www.comune.roma.it/SUAFF-public/suaff-npa-public/trasparenza/{rid}"
    print("==", cig, url)
    st, h, body, _ = documenti._get(b + "/lotto", headers={"accept": "application/json"})
    print("   lotto", st, body[:700].decode("utf-8", "ignore"))
    st, h, body, _ = documenti._get(b, headers={"accept": "application/json"})
    print("   scheda", st, body[:900].decode("utf-8", "ignore"))
