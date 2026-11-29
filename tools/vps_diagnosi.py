"""Diagnosi sul server italiano: Comune di Roma SUAFF con l'indirizzo di download vero."""
import sys, time
sys.path.insert(0, "/opt/garapronta")
import documenti
for cig, url in [('BDEA04A7FC', 'https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/61205'), ('BDC97CD2BD', 'https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/57251'), ('BD9179A197', 'https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/51390'), ('BDD8E030BE', 'https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/58222'), ('BD8CC9484A', 'https://www.comune.roma.it/SUAFF-public/#/trasparenza/repository/51060')]:
    t = time.time()
    f = documenti.roma_suaff(url)
    print(f"== {cig} {round(time.time()-t)}s {len(f)} file {[n for n, _ in f][:6]}", flush=True)
