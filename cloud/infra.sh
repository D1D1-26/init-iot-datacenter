#!/usr/bin/env bash
# Membuat seluruh resource Azure INIT. Aman dijalankan ulang. Tidak berisi rahasia.
# Pakai (Git Bash):  bash cloud/infra.sh
#
# Di resource group lama hanya ditambahkan: satu sambungan private endpoint dan database db_init_iot
# pada server psq-bt-apps. Firewall, parameter, dan database lain tidak disentuh.
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh

MYIP=$(curl -fsS https://api.ipify.org)
[ -f "$SSH_KEY" ] || ssh-keygen -q -t ed25519 -N "" -C init-iot-dc -f "$SSH_KEY"
PG_ID=$(az postgres flexible-server show -g "$PG_RG" -n "$PG_SERVER" --query id -o tsv)

step "Resource group"
az group create -n "$RG" -l "$LOC" --tags project=init-iot-dc -o none

step "NSG"
az network nsg create -g "$RG" -n "$NSG" -o none
rule() { az network nsg rule create -g "$RG" --nsg-name "$NSG" --direction Inbound -o none "$@"; }
rule -n Allow-MQTT-TLS --priority 100 --access Allow --protocol Tcp --source-address-prefixes Internet --destination-address-prefixes "$NET_VM" --destination-port-ranges 8883
rule -n Allow-SSH-Admin --priority 110 --access Allow --protocol Tcp --source-address-prefixes "$MYIP/32" --destination-address-prefixes "$NET_VM" --destination-port-ranges 22
rule -n Allow-App-To-VM --priority 120 --access Allow --protocol Tcp --source-address-prefixes "$NET_APP" --destination-address-prefixes "$NET_VM" --destination-port-ranges 1883 8001
rule -n Allow-PostgreSQL --priority 130 --access Allow --protocol Tcp --source-address-prefixes "$NET_APP" "$NET_VM" --destination-address-prefixes "$NET_DB" --destination-port-ranges 5432
rule -n Deny-VNet-Other --priority 4000 --access Deny --protocol '*' --source-address-prefixes VirtualNetwork --destination-address-prefixes '*' --destination-port-ranges '*'

step "VNet dan subnet"
az network vnet show -g "$RG" -n "$VNET" -o none 2>/dev/null || az network vnet create -g "$RG" -n "$VNET" --address-prefixes 10.60.0.0/16 -o none
subnet() { local n=$1; shift; az network vnet subnet show -g "$RG" --vnet-name "$VNET" -n "$n" -o none 2>/dev/null || az network vnet subnet create -g "$RG" --vnet-name "$VNET" -n "$n" --nsg "$NSG" -o none "$@"; }
subnet snet-app --address-prefixes "$NET_APP" --delegations Microsoft.Web/serverFarms
subnet snet-vm --address-prefixes "$NET_VM"
subnet snet-db --address-prefixes "$NET_DB" --private-endpoint-network-policies Enabled

step "Private endpoint ke $PG_SERVER"
ZONE=privatelink.postgres.database.azure.com
az network private-endpoint show -g "$RG" -n "$PE" -o none 2>/dev/null ||
  az network private-endpoint create -g "$RG" -n "$PE" --vnet-name "$VNET" --subnet snet-db \
    --private-connection-resource-id "$PG_ID" --group-id postgresqlServer --connection-name "$PE" -o none
az network private-dns zone show -g "$RG" -n "$ZONE" -o none 2>/dev/null || az network private-dns zone create -g "$RG" -n "$ZONE" -o none
az network private-dns link vnet show -g "$RG" -z "$ZONE" -n link-init -o none 2>/dev/null ||
  az network private-dns link vnet create -g "$RG" -z "$ZONE" -n link-init -v "$VNET" -e false -o none
az network private-endpoint dns-zone-group create -g "$RG" --endpoint-name "$PE" -n default --private-dns-zone "$ZONE" --zone-name pg -o none

step "Database $DB_NAME"
az postgres flexible-server db show -g "$PG_RG" -s "$PG_SERVER" -n "$DB_NAME" -o none 2>/dev/null ||
  az postgres flexible-server db create -g "$PG_RG" -s "$PG_SERVER" -n "$DB_NAME" --charset UTF8 --collation en_US.utf8 -o none

step "Key Vault"
# Mode access policy: akun ini Contributor, jadi tidak bisa memberi role RBAC
az keyvault show -n "$KV" -o none 2>/dev/null ||
  az keyvault create -g "$RG" -n "$KV" -l "$LOC" --enable-rbac-authorization false --retention-days 7 -o none

step "App Service"
az appservice plan show -g "$RG" -n "$PLAN" -o none 2>/dev/null || az appservice plan create -g "$RG" -n "$PLAN" --is-linux --sku B1 -o none
az webapp show -g "$RG" -n "$APP" -o none 2>/dev/null ||
  az webapp create -g "$RG" -p "$PLAN" -n "$APP" --runtime "PHP:8.4" --https-only true -o none
az webapp config set -g "$RG" -n "$APP" --always-on true --ftps-state Disabled --min-tls-version 1.2 --http20-enabled true -o none
az webapp vnet-integration add -g "$RG" -n "$APP" --vnet "$VNET" --subnet snet-app -o none
APP_MI=$(az webapp identity assign -g "$RG" -n "$APP" --query principalId -o tsv)

step "VM"
az network public-ip show -g "$RG" -n "$PIP" -o none 2>/dev/null ||
  az network public-ip create -g "$RG" -n "$PIP" --sku Standard --allocation-method Static --dns-name "$DNS_LABEL" -o none
az vm show -g "$RG" -n "$VM" -o none 2>/dev/null ||
  az vm create -g "$RG" -n "$VM" --image Canonical:ubuntu-26_04-lts:server:latest --size Standard_B1ms \
    --vnet-name "$VNET" --subnet snet-vm --nsg "" --public-ip-address "$PIP" --private-ip-address "$VM_IP" \
    --admin-username "$VM_USER" --ssh-key-values "$(cat "$SSH_KEY.pub")" --authentication-type ssh \
    --storage-sku StandardSSD_LRS --os-disk-size-gb 30 --assign-identity '[system]' -o none
VM_MI=$(az vm show -g "$RG" -n "$VM" --query identity.principalId -o tsv)

step "Izin baca rahasia untuk App Service dan VM"
for id in "$APP_MI" "$VM_MI"; do az keyvault set-policy -n "$KV" --object-id "$id" --secret-permissions get list -o none; done

step "Selesai"
