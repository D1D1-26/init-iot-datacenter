#!/usr/bin/env bash
# Membuat rahasia cloud langsung di Key Vault. Yang sudah ada tidak diganti. Nilainya tidak pernah ditampilkan.
# Pakai (Git Bash):  bash cloud/secrets.sh
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh

TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
winpath() { command -v cygpath >/dev/null && cygpath -m "$1" || echo "$1"; }
export MQTT_FQDN
python - "$(winpath "$TMP")" <<'PY'
import base64, json, os, secrets, string, sys
out, abc = sys.argv[1], string.ascii_letters + string.digits
rnd = lambda n: "".join(secrets.choice(abc) for _ in range(n))
nodes = [{"node_id": f"INIT-NODE-0{i}", "api_key": rnd(40)} for i in range(1, 5)]
values = {
    "app-key": "base64:" + base64.b64encode(os.urandom(32)).decode(),
    "db-password": rnd(40), "mqtt-password": rnd(40), "ai-token": rnd(48),
    "admin-password": rnd(16), "tech-password": rnd(16),
    "node-credentials": json.dumps(nodes),        # dipakai sekali oleh init:setup
}
for name, value in values.items():
    with open(os.path.join(out, name), "w", newline="") as f:
        f.write(value)
PY
existing=$(az keyvault secret list --vault-name "$KV" --query "[].name" -o tsv)
for f in "$TMP"/*; do
  n=$(basename "$f")
  if grep -qx "$n" <<<"$existing"; then echo "  $n sudah ada"; continue; fi
  az keyvault secret set --vault-name "$KV" -n "$n" --file "$(winpath "$f")" --encoding utf-8 -o none
  echo "  $n dibuat"
done

# Kunci INIT-NODE-01 untuk ESP32 asli, hanya di laptop ini dan di-gitignore
az keyvault secret show --vault-name "$KV" -n node-credentials --query value -o tsv | python -c "
import json, os, sys
node = next(n for n in json.load(sys.stdin) if n['node_id'] == 'INIT-NODE-01')
json.dump({**node, 'broker': os.environ['MQTT_FQDN']}, open('../firmware/credentials.cloud.json', 'w'), indent=4)"
echo "  firmware/credentials.cloud.json siap"
