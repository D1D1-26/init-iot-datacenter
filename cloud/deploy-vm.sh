#!/usr/bin/env bash
# Memasang broker MQTT, mesin AI, penerima, dan simulator di VM. Jalankan setelah cloud/build.sh.
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh

step "Mengirim paket ke VM"
cat > ../.run/cloud/cloud.env <<EOF
KEY_VAULT=$KV
APP_NAME=INIT
APP_ENV=production
APP_DEBUG=false
APP_URL=$APP_URL
APP_TIMEZONE=UTC
APP_LOCALE=id
LOG_CHANNEL=stderr
LOG_LEVEL=warning
DB_CONNECTION=pgsql
DB_HOST=$PG_HOST
DB_PORT=5432
DB_DATABASE=$DB_NAME
DB_USERNAME=$DB_USER
DB_SSLMODE=require
CACHE_STORE=database
SESSION_DRIVER=database
QUEUE_CONNECTION=sync
MQTT_HOST=127.0.0.1
MQTT_PORT=1883
MQTT_TLS_PORT=8883
MQTT_USERNAME=init-backend
MQTT_PUBLIC_HOST=$MQTT_FQDN
MQTT_BIND=127.0.0.1,$VM_IP
MQTT_BACKEND_NET=$NET_APP
AI_HOST=$VM_IP
AI_URL=http://$VM_IP:8001
EOF
vm_ssh 'sudo rm -rf /tmp/init-src && mkdir -p /tmp/init-src && tar -xz -C /tmp/init-src' < ../.run/cloud/init.tgz
vm_ssh 'cat > /tmp/init-src/cloud.env' < ../.run/cloud/cloud.env

step "Memasang"
vm_ssh 'sudo bash /tmp/init-src/cloud/vm/setup.sh /tmp/init-src && sudo rm -rf /tmp/init-src'
step "Selesai"
