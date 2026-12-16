# Menyalakan semua layanan INIT di laptop ini.
#   .\start.ps1            semua layanan
#   .\start.ps1 -NoSim     tanpa simulator
#   .\start.ps1 -Usb       ESP32 ikut tersambung lewat kabel USB (tanpa Wi-Fi)
param([switch]$NoSim, [switch]$Usb)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$run = Join-Path $root '.run'
New-Item -ItemType Directory -Force $run | Out-Null
$pidFile = Join-Path $run 'pids.json'

& (Join-Path $root 'stop.ps1') -Quiet

$php = (Get-Command php -ErrorAction SilentlyContinue).Source
if (-not $php) { $php = (Get-ChildItem 'C:\develop\php\*\php.exe' -ErrorAction SilentlyContinue | Select-Object -First 1).FullName }
$node = (Get-Command node -ErrorAction SilentlyContinue).Source
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not $php) { throw 'PHP tidak ditemukan.' }
if (-not $node) { throw 'Node.js tidak ditemukan.' }
if (-not (Test-Path $python)) { throw 'Python .venv belum dibuat.' }
if (-not (Test-Path "$root\web\.env")) { throw 'web\.env belum ada.' }

$pg = Get-Service 'postgresql-x64-18' -ErrorAction SilentlyContinue
if ($pg -and $pg.Status -ne 'Running') { throw 'PostgreSQL belum berjalan. Nyalakan service postgresql-x64-18 di services.msc.' }

# Rahasia dibaca dari web\.env dan hanya diteruskan ke proses yang butuh
$envFile = @{}
Get-Content "$root\web\.env" | Where-Object { $_ -match '^\s*([A-Z0-9_]+)=(.*)$' } | ForEach-Object { $envFile[$Matches[1]] = $Matches[2].Trim('"') }
$port = [int]$envFile['INIT_PUBLIC_PORT']

foreach ($p in 8001, 1883, 8883, $port) {
    if (Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue) { throw "Port $p sudah dipakai program lain." }
}

$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUNBUFFERED = '1'
$opcache = '-d zend_extension=opcache -d opcache.enable=1 -d opcache.enable_cli=1 -d expose_php=0'
$started = @()
function Start-InitService([string]$name, [string]$exe, [string]$arguments, [string]$dir) {
    $p = Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $dir -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput "$run\$name.log" -RedirectStandardError "$run\$name.err.log"
    $script:started += [pscustomobject]@{ name = $name; id = $p.Id; start = $p.StartTime.ToString('o') }
    ConvertTo-Json -InputObject @($script:started) | Out-File $pidFile -Encoding utf8
    Write-Host ("  {0,-10} PID {1}" -f $name, $p.Id)
}
function Wait-Port([int]$p, [string]$name) {
    for ($i = 0; $i -lt 60; $i++) {
        if (Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue) { return }
        Start-Sleep -Milliseconds 500
    }
    Write-Warning "$name belum siap setelah 30 detik. Lihat .run\$name.err.log"
}

Write-Host 'Menyalakan INIT...'
$env:AI_TOKEN = $envFile['AI_TOKEN']
Start-InitService 'ai' $python '-m uvicorn api:app --host 127.0.0.1 --port 8001 --no-access-log' "$root\ai-service"
Remove-Item Env:AI_TOKEN
Start-InitService 'broker' $node '--env-file=../web/.env server.js' "$root\broker"
Start-InitService 'web' $php "$opcache -S 0.0.0.0:$port ../vendor/laravel/framework/src/Illuminate/Foundation/resources/server.php" "$root\web\public"
Wait-Port 8001 'ai'
Wait-Port 1883 'broker'
Start-InitService 'penerima' $php 'artisan mqtt:listen' "$root\web"
if (-not $NoSim) { Start-InitService 'simulator' $python 'simulator.py' "$root\simulator" }
if ($Usb) { Start-InitService 'esp32-usb' $python 'serial_bridge.py' "$root\firmware" }
Wait-Port $port 'web'

$ip = (Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | Select-Object -First 1).IPv4Address.IPAddress
Write-Host ''
Write-Host "Dashboard laptop : http://localhost:$port"
if ($ip) {
    Write-Host "Dari HP (1 Wi-Fi): http://${ip}:$port"
    Write-Host "Broker ESP32     : $ip port 8883"
}
Write-Host 'Log ada di folder .run. Matikan dengan .\stop.ps1'
