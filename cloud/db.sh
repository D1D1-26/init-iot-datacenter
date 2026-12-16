#!/usr/bin/env bash
# Membuat akun database INIT di server bersama, memakai login Entra Anda lewat VM. Aman diulang.
# Hanya menyentuh akun init_app dan database db_init_iot. Password dikirim sebagai hash SCRAM, bukan teks asli.
# Pakai (Git Bash):  bash cloud/db.sh
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh

ADMIN=$(az postgres flexible-server microsoft-entra-admin list -g "$PG_RG" -s "$PG_SERVER" --query "[0].principalName" -o tsv)
TOKEN=$(az account get-access-token --resource-type oss-rdbms --query accessToken -o tsv)
HASH=$(az keyvault secret show --vault-name "$KV" -n db-password --query value -o tsv | python -c '
import base64, hashlib, hmac, os, sys
b = lambda x: base64.b64encode(x).decode()
salt, n = os.urandom(16), 4096
k = hashlib.pbkdf2_hmac("sha256", sys.stdin.read().strip().encode(), salt, n)
client, server = (hmac.new(k, m, "sha256").digest() for m in (b"Client Key", b"Server Key"))
print(f"SCRAM-SHA-256${n}:{b(salt)}${b(hashlib.sha256(client).digest())}:{b(server)}")' | tr -d '\r')

step "Akun $DB_USER dan hak di $DB_NAME"
{
  printf '%s\n' "$TOKEN"
  cat <<SQL
\set ON_ERROR_STOP on
select not exists (select from pg_roles where rolname = '$DB_USER') as baru \gset
\if :baru
  create role $DB_USER login nosuperuser nocreatedb nocreaterole connection limit 10 password '$HASH';
\else
  alter role $DB_USER connection limit 10 password '$HASH';
\endif
alter role $DB_USER set timezone to 'UTC';
revoke connect, temporary on database $DB_NAME from public;
grant connect, temporary on database $DB_NAME to $DB_USER;
grant usage, create on schema public to $DB_USER;
\echo --- hak akun
select rolname, rolsuper, rolcreatedb, rolcreaterole, rolconnlimit from pg_roles where rolname = '$DB_USER';
SQL
} | vm_ssh "read -r PGPASSWORD; export PGPASSWORD; psql -X 'host=$PG_HOST dbname=$DB_NAME user=$ADMIN sslmode=require' -f -"
