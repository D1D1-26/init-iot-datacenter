#!/usr/bin/env bash
# Membuat paket deploy. Folder kerja lokal (vendor, node_modules) tidak diubah. Hasil: .run/cloud/init.tgz
# Pakai (Git Bash):  bash cloud/build.sh              dari commit terakhir
#                    bash cloud/build.sh --worktree   termasuk perubahan yang belum di-commit
set -euo pipefail
cd "$(dirname "$0")/.."
command -v php >/dev/null || PATH="$(ls -d /c/develop/php/php-*/ | head -1):$PATH"
command -v composer >/dev/null || PATH="/c/ProgramData/ComposerSetup/bin:$PATH"
OUT=.run/cloud
rm -rf "$OUT/src" && mkdir -p "$OUT/src"
REF=HEAD
LABEL=$(git rev-parse --short HEAD)
if [ "${1:-}" = --worktree ]; then
  # Indeks sementara: branch, commit, dan staging Anda tidak berubah. Berkas di .gitignore tetap tidak ikut.
  export GIT_INDEX_FILE="$PWD/$OUT/index"
  git read-tree HEAD
  git -c core.safecrlf=false add -A
  REF=$(git write-tree)
  unset GIT_INDEX_FILE
  rm -f "$OUT/index"
  LABEL="$LABEL + perubahan lokal"
fi
git archive "$REF" ai-service broker simulator web cloud requirements.txt | tar -x -C "$OUT/src"
(cd web && npm run build >/dev/null)
cp -r web/public/build "$OUT/src/web/public/"
(cd "$OUT/src/web" && rm -rf tests && composer install --no-dev --optimize-autoloader --no-interaction --quiet)
(cd "$OUT/src/broker" && npm ci --omit=dev --silent)
tar --owner=0 --group=0 -czf "$OUT/init.tgz" -C "$OUT/src" .
echo "$LABEL -> $OUT/init.tgz ($(du -h "$OUT/init.tgz" | cut -f1))"
