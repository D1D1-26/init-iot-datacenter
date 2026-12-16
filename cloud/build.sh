#!/usr/bin/env bash
# Membuat paket deploy dari commit terakhir. Folder kerja lokal (vendor, node_modules) tidak diubah.
# Pakai (Git Bash):  bash cloud/build.sh        hasil: .run/cloud/init.tgz
set -euo pipefail
cd "$(dirname "$0")/.."
command -v php >/dev/null || PATH="$(ls -d /c/develop/php/php-*/ | head -1):$PATH"
command -v composer >/dev/null || PATH="/c/ProgramData/ComposerSetup/bin:$PATH"
OUT=.run/cloud
rm -rf "$OUT/src" && mkdir -p "$OUT/src"
git archive HEAD ai-service broker simulator web cloud requirements.txt | tar -x -C "$OUT/src"
(cd web && npm run build >/dev/null)
cp -r web/public/build "$OUT/src/web/public/"
(cd "$OUT/src/web" && rm -rf tests && composer install --no-dev --optimize-autoloader --no-interaction --quiet)
(cd "$OUT/src/broker" && npm ci --omit=dev --silent)
tar --owner=0 --group=0 -czf "$OUT/init.tgz" -C "$OUT/src" .
echo "$(git rev-parse --short HEAD) -> $OUT/init.tgz ($(du -h "$OUT/init.tgz" | cut -f1))"
