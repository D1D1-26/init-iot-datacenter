#!/bin/bash
# Dijalankan di VM sebagai root oleh cloud/deploy-vm.sh. Aman diulang.
set -euo pipefail
SRC=$1
export DEBIAN_FRONTEND=noninteractive
if ! command -v php >/dev/null || ! command -v node >/dev/null || ! command -v psql >/dev/null; then
  apt-get update -q
  apt-get install -yq --no-install-recommends python3-venv nodejs php-cli php-pgsql php-mbstring php-xml php-curl postgresql-client rsync jq
fi
id init >/dev/null 2>&1 || useradd --system --home-dir /opt/init --shell /usr/sbin/nologin init

mkdir -p /opt/init /etc/init
systemctl stop init-simulator init-penerima init-ai init-mqtt 2>/dev/null || true
# Model AI hasil "Latih AI" di VM dan folder storage dipertahankan
rsync -a --delete --exclude .venv --exclude /web/storage --exclude /ai-service/models --exclude /cloud "$SRC/" /opt/init/
rsync -a --ignore-existing "$SRC/web/storage" /opt/init/web/
rsync -a --ignore-existing "$SRC/ai-service/models" /opt/init/ai-service/
mkdir -p /opt/init/web/storage/framework/{cache/data,sessions,views} /opt/init/web/storage/logs /opt/init/web/bootstrap/cache
chown -R root:root /opt/init
chown -R init:init /opt/init/web/storage /opt/init/web/bootstrap/cache /opt/init/ai-service/models
[ -x /opt/init/.venv/bin/python ] || python3 -m venv /opt/init/.venv
grep -v -E 'pytest|httpx|pyserial' /opt/init/requirements.txt > /tmp/req.txt
/opt/init/.venv/bin/pip install -q --disable-pip-version-check --no-cache-dir -r /tmp/req.txt

install -m 644 "$SRC/cloud.env" /etc/init/cloud.env
install -m 755 "$SRC/cloud/vm/init-secrets" /usr/local/sbin/init-secrets
install -m 755 "$SRC/cloud/vm/init-artisan" /usr/local/bin/init-artisan
install -m 644 "$SRC"/cloud/vm/*.service "$SRC"/cloud/vm/*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl restart init-secrets
# Kolom baru harus ada sebelum kode baru menyala. Pada pemasangan pertama database memang belum siap (lihat first-setup.sh).
/usr/local/bin/init-artisan migrate --force || echo 'PERINGATAN: migrasi database gagal atau database belum dibuat'
systemctl enable -q --now init-mqtt init-ai init-penerima init-simulator init-prune.timer
