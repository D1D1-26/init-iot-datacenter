#!/usr/bin/env bash
# Migrasi database, akun admin dan teknisi, serta 4 node. Aman diulang.
# Password dan kunci node diambil VM langsung dari Key Vault.
# Pakai (Git Bash):  bash cloud/first-setup.sh
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh
vm_ssh "sudo KV=$KV bash -s" <<'REMOTE'
set -euo pipefail
tok=$(curl -fsS -H Metadata:true "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fvault.azure.net" | jq -r .access_token)
kv() { curl -fsS -H "Authorization: Bearer $tok" "https://$KV.vault.azure.net/secrets/$1?api-version=7.4" | jq -r .value; }
set -a; . /etc/init/cloud.env; . /run/init/web.env
INIT_ADMIN_PASSWORD=$(kv admin-password); INIT_TECH_PASSWORD=$(kv tech-password); INIT_NODE_CREDENTIALS=$(kv node-credentials); set +a
cd /opt/init/web && runuser -u init -- php artisan init:setup
REMOTE
