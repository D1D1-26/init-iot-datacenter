# Mematikan layanan yang dinyalakan start.ps1 (hanya proses itu, bukan program lain).
param([switch]$Quiet)
$pidFile = Join-Path $PSScriptRoot '.run\pids.json'
if (-not (Test-Path $pidFile)) {
    if (-not $Quiet) { Write-Host 'Tidak ada layanan INIT yang tercatat.' }
    return
}
$services = Get-Content $pidFile -Raw | ConvertFrom-Json
foreach ($s in $services) {
    $p = Get-Process -Id $s.id -ErrorAction SilentlyContinue
    # PID bisa dipakai ulang Windows, jadi waktu mulainya ikut dicocokkan
    if (-not $p -or [math]::Abs(($p.StartTime - [datetime]$s.start).TotalSeconds) -gt 2) { continue }
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$($s.id)" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Stop-Process -Id $s.id -Force -ErrorAction SilentlyContinue
    if (-not $Quiet) { Write-Host "$($s.name) dimatikan" }
}
Remove-Item $pidFile
