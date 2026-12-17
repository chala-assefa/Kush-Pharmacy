$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

Write-Host "====================================================" -ForegroundColor Cyan
Write-Host "   KUSH PHARMACY POS v6.1 — PC + MOBILE LAUNCHER    " -ForegroundColor Cyan
Write-Host "====================================================" -ForegroundColor Cyan

Write-Host "`n[1/2] Checking Python dependencies..." -ForegroundColor Yellow
python -m pip install -r requirements.txt --quiet

$customAdminPin = Read-Host "`nEnter Admin PIN (press Enter for default: 1234)"
$env:PHARMACY_ADMIN_PIN = if ([string]::IsNullOrWhiteSpace($customAdminPin)) { "1234" } else { $customAdminPin.Trim() }

$customStaffPin = Read-Host "Enter Assistant/Cashier PIN (press Enter for default: 0000)"
$env:PHARMACY_STAFF_PIN = if ([string]::IsNullOrWhiteSpace($customStaffPin)) { "0000" } else { $customStaffPin.Trim() }

# Detect Local Wi-Fi IP
$localIP = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
    $_.InterfaceAlias -notmatch "Loopback|Tailscale" -and $_.IPAddress -notlike "169.254.*"
} | Select-Object -First 1).IPAddress

# Detect Permanent Tailscale IP and Hostname
$tsIP = $null
$tsDnsName = $null
$tsCmd = Get-Command tailscale -ErrorAction SilentlyContinue
if (-not $tsCmd -and (Test-Path "$env:ProgramFiles\Tailscale\tailscale.exe")) {
    $tsCmd = "$env:ProgramFiles\Tailscale\tailscale.exe"
}

if ($tsCmd) {
    try {
        $tsIP = (& $tsCmd ip -4 2>$null | Select-Object -First 1).Trim()
        $tsJson = & $tsCmd status --json 2>$null | ConvertFrom-Json
        if ($tsJson.Self.DNSName) {
            $tsDnsName = $tsJson.Self.DNSName.TrimEnd('.')
        }
    } catch {}
}

if (-not $tsIP) {
    $tsIP = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
        $_.InterfaceAlias -match "Tailscale" -or $_.IPAddress -like "100.*"
    } | Select-Object -First 1).IPAddress
}

Write-Host "`n[2/2] Starting Kush Pharmacy POS server on 0.0.0.0:8000..." -ForegroundColor Green
$uvicornProc = Start-Process -FilePath "python" `
    -ArgumentList "-m", "uvicorn", "server_api:app", "--host", "0.0.0.0", "--port", "8000" `
    -WorkingDirectory $PSScriptRoot `
    -PassThru

Start-Sleep -Seconds 2

$primaryUrl = if ($tsDnsName) { "http://$($tsDnsName):8000/assistant" } elseif ($tsIP) { "http://$($tsIP):8000/assistant" } else { "http://127.0.0.1:8000/assistant" }
Start-Process $primaryUrl

Write-Host "`n====================================================" -ForegroundColor DarkGray
Write-Host "  BOOKMARK THESE PERMANENT LINKS IN CHROME:" -ForegroundColor Cyan
if ($tsDnsName) {
    Write-Host "  PERMANENT LINK (NAME): http://$($tsDnsName):8000" -ForegroundColor Green
}
if ($tsIP) {
    Write-Host "  PERMANENT LINK (IP):   http://$($tsIP):8000" -ForegroundColor Green
}
if (-not $tsIP -and -not $tsDnsName) {
    Write-Host "  [!] Tailscale not detected yet. Install from https://tailscale.com" -ForegroundColor Yellow
}
if ($localIP) {
    Write-Host "  SAME WI-FI LINK:       http://$($localIP):8000" -ForegroundColor White
}
Write-Host "  THIS PC ONLY:          http://127.0.0.1:8000" -ForegroundColor White
Write-Host "----------------------------------------------------" -ForegroundColor DarkGray
Write-Host "  STAFF PIN: $($env:PHARMACY_STAFF_PIN)   |   ADMIN PIN: $($env:PHARMACY_ADMIN_PIN)" -ForegroundColor Yellow
Write-Host "====================================================" -ForegroundColor DarkGray
Write-Host "Keep this window open while using the POS. Press Ctrl+C to stop.`n" -ForegroundColor Yellow

try {
    Wait-Process -Id $uvicornProc.Id
} finally {
    if ($uvicornProc -and -not $uvicornProc.HasExited) {
        Write-Host "`nStopping POS server..." -ForegroundColor Yellow
        Stop-Process -Id $uvicornProc.Id -Force -ErrorAction SilentlyContinue
    }
}
