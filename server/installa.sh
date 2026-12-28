#!/bin/bash
# Installa o aggiorna l'archivio privato sul server. Si può rilanciare: non tocca mai le ditte né la chiave già presenti.
# Scrive in /tmp/esito_archivio.json solo conteggi e ok/non ok.
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); U=gparchivio; D=/opt/gparchivio
id $U >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin $U
install -d -o root -g root -m 755 $D
install -d -o $U -g $U -m 700 /etc/gparchivio /var/lib/gparchivio
[ -x $D/venv/bin/python ] || python3 -m venv $D/venv
$D/venv/bin/pip install -q 'cryptography>=42,<47'
install -o root -g root -m 644 "$Q/archivio.py" $D/archivio.py
gp() { runuser -u $U -- $D/venv/bin/python $D/archivio.py "$@"; }
cd /tmp
gp prova > /tmp/prova_archivio.json                 # su una cartella usa e getta: se fallisce, ci si ferma qui
gp prepara >/dev/null
if [ -z "$(gp elenco)" ]; then                      # la prima volta: la ditta inventata
  runuser -u $U -- $D/venv/bin/python -c "import sys; sys.path.insert(0,'$D'); import archivio as A; A.Archivio().salva(A.ESEMPIO)"
fi
cat > /etc/systemd/system/gparchivio-copia.service <<S
[Unit]
Description=Copia notturna dell'archivio privato GaraPronta
[Service]
Type=oneshot
User=$U
UMask=0077
ExecStart=$D/venv/bin/python $D/archivio.py copia
ExecStart=$D/venv/bin/python $D/archivio.py stato
ProtectSystem=strict
ReadWritePaths=/var/lib/gparchivio
ProtectHome=yes
PrivateTmp=yes
PrivateNetwork=yes
NoNewPrivileges=yes
S
cat > /etc/systemd/system/gparchivio-copia.timer <<S
[Unit]
Description=Ogni notte la copia dell'archivio privato GaraPronta
[Timer]
OnCalendar=*-*-* 02:20
Persistent=true
[Install]
WantedBy=timers.target
S
systemctl daemon-reload
systemctl enable --now gparchivio-copia.timer >/dev/null 2>&1
systemctl start gparchivio-copia.service
gp stato > /tmp/stato_archivio.json
altri=$(runuser -u nobody -- cat /etc/gparchivio/chiave >/dev/null 2>&1 && echo true || echo false)
python3 - "$altri" "$(systemctl is-active gparchivio-copia.timer)" > /tmp/esito_archivio.json <<'P'
import json, sys, datetime
p, s = json.load(open("/tmp/prova_archivio.json")), json.load(open("/tmp/stato_archivio.json"))
print(json.dumps({"quando": f"{datetime.datetime.now(datetime.timezone.utc):%Y-%m-%dT%H:%MZ}", "controlli": len(p), "controlli_riusciti": sum(p.values()), "falliti": [k for k, v in p.items() if not v],
                  "stato": s, "chiave_leggibile_da_altri": sys.argv[1] == "true", "copia_notturna": sys.argv[2]}, ensure_ascii=False, indent=1))
P
rm -f /tmp/prova_archivio.json /tmp/stato_archivio.json
