# Nama resource Azure INIT, dibaca semua skrip di folder ini. Tidak ada rahasia di sini.
LOC=southeastasia
RG=rg-init-iot-dc
NSG=nsg-init-iot-dc
VNET=vnet-init-iot-dc
NET_APP=10.60.1.0/26
NET_VM=10.60.2.0/27
NET_DB=10.60.3.0/28
PE=pe-pg-init-iot-dc
KV=kv-init-iot-dc
PLAN=asp-init-iot-dc
APP=init-iot-dc
APP_URL="https://$APP.azurewebsites.net"
VM=vm-init-iot-dc
VM_IP=10.60.2.10
VM_USER=initadmin
PIP=pip-init-iot-dc
DNS_LABEL=init-iot-mqtt
MQTT_FQDN="$DNS_LABEL.$LOC.cloudapp.azure.com"
SSH_KEY="$HOME/.ssh/init_iot_dc"

# Server database lama (dipakai bersama aplikasi lain, jangan diubah)
PG_RG=rg-init-bt-apps
PG_SERVER=psq-bt-apps
PG_HOST="$PG_SERVER.postgres.database.azure.com"
DB_NAME=db_init_iot
DB_USER=init_app

export AZURE_CORE_COLLECT_TELEMETRY=no AZURE_CORE_ONLY_SHOW_ERRORS=true
# az.cmd salah membaca tanda kurung dan pipa, jadi di Windows Python-nya dipanggil langsung
AZ_PY="/c/Program Files/Microsoft SDKs/Azure/CLI2/python.exe"
az() {
  if [ -f "$AZ_PY" ]; then
    local code=0
    MSYS_NO_PATHCONV=1 "$AZ_PY" -IBm azure.cli "$@" | tr -d '\r' || code=$?
    return $code
  fi
  command az "$@"
}
step() { echo "[$(date +%H:%M:%S)] $*"; }
vm_ssh() { ssh -i "$SSH_KEY" -o StrictHostKeyChecking=accept-new "$VM_USER@$MQTT_FQDN" "$@"; }

# Berhenti jika akun Azure yang aktif bukan langganan yang memuat server database
set -o pipefail
az postgres flexible-server show -g "$PG_RG" -n "$PG_SERVER" --query name -o tsv >/dev/null ||
  { echo "Langganan Azure yang aktif salah. Periksa: az account show"; exit 1; }
