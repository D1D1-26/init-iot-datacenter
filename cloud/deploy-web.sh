#!/usr/bin/env bash
# Memasang Laravel ke App Service. Jalankan setelah cloud/build.sh.
#   bash cloud/deploy-web.sh              kode saja
#   bash cloud/deploy-web.sh --settings   kode dan pengaturan aplikasi (pertama kali, atau jika pengaturan berubah)
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh
OUT=../.run/cloud
kv() { echo "@Microsoft.KeyVault(VaultName=$KV;SecretName=$1)"; }

if [ "${1:-}" = --settings ]; then
step "Pengaturan aplikasi (rahasia dirujuk ke Key Vault)"
az webapp config appsettings set -g "$RG" -n "$APP" -o none --settings \
  APP_NAME=INIT APP_ENV=production APP_DEBUG=false APP_URL="$APP_URL" APP_TIMEZONE=UTC APP_LOCALE=id APP_FALLBACK_LOCALE=en \
  APP_KEY="$(kv app-key)" LOG_CHANNEL=stderr LOG_LEVEL=warning BCRYPT_ROUNDS=12 \
  DB_CONNECTION=pgsql DB_HOST="$PG_HOST" DB_PORT=5432 DB_DATABASE="$DB_NAME" DB_USERNAME="$DB_USER" DB_PASSWORD="$(kv db-password)" DB_SSLMODE=require \
  SESSION_DRIVER=database SESSION_LIFETIME=120 SESSION_SECURE_COOKIE=true CACHE_STORE=database QUEUE_CONNECTION=sync MAIL_MAILER=log \
  MQTT_HOST="$VM_IP" MQTT_PORT=1883 MQTT_TLS_PORT=8883 MQTT_PUBLIC_HOST="$MQTT_FQDN" MQTT_USERNAME=init-backend MQTT_PASSWORD="$(kv mqtt-password)" \
  AI_URL="http://$VM_IP:8001" AI_TOKEN="$(kv ai-token)" \
  TRUSTED_PROXIES='*' CORS_ALLOWED_ORIGINS='https://localhost,capacitor://localhost' \
  SCM_DO_BUILD_DURING_DEPLOYMENT=false WEBSITES_CONTAINER_START_TIME_LIMIT=600
az webapp config set -g "$RG" -n "$APP" --startup-file "bash /home/site/wwwroot/startup.sh" --generic-configurations '{"healthCheckPath": "/up"}' -o none
# Unggahan hanya lewat akun Azure, bukan password publish
for p in scm ftp; do
  az resource update -g "$RG" --namespace Microsoft.Web --parent "sites/$APP" --resource-type basicPublishingCredentialsPolicies -n $p --set properties.allow=false -o none
done
sleep 90   # perubahan pengaturan me-restart situs; unggahan yang terlalu cepat akan gagal
fi

step "Mengunggah paket"
rm -rf "$OUT/webpkg" && mkdir -p "$OUT/webpkg"
tar --owner=0 --group=0 -czf "$OUT/webpkg/web.tgz" -C "$OUT/src/web" .
cp web/startup.sh web/nginx.conf "$OUT/webpkg/"
python -c "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', sys.argv[2])" "$OUT/webpkg" "$OUT/webpkg"
az webapp deploy -g "$RG" -n "$APP" --type zip --src-path "$OUT/webpkg.zip" --clean true --restart true --track-status false -o none
sleep 20
curl -s -o /dev/null --retry 30 --retry-delay 6 --retry-all-errors -f "$APP_URL/up"
step "Selesai: $APP_URL"
