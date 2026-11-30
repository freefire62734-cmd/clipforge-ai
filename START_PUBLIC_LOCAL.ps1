# ClipForge AI - start/restart the full public stack.
# Run: powershell -ExecutionPolicy Bypass -File "C:\Users\freef\OneDrive\Documents\Default Project\clipforge-ai\START_PUBLIC.ps1"
# Writes the current public URLs to LIVE_URLS.txt next to this script.

$ErrorActionPreference = "Stop"
$root     = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend  = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$tmp      = Join-Path $env:LOCALAPPDATA "Temp\opencode"
New-Item -ItemType Directory -Force $tmp | Out-Null

$node   = "C:\Program Files\nodejs\node.exe"
$cf     = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
$lt     = Join-Path $env:APPDATA "npm\lt.cmd"
$python = Join-Path $backend ".venv\Scripts\python.exe"
if (-not (Test-Path $node))   { throw "node.exe not found at $node" }
if (-not (Test-Path $cf))     { throw "cloudflared.exe not found at $cf" }
if (-not (Test-Path $lt))     { throw "localtunnel CLI not found at $lt. Run: npm install -g localtunnel" }
if (-not (Test-Path $python)) { $python = "python" }

function Stop-Stale {
  Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'cloudflared\.exe.*tunnel|next.*start|node.*server\.js|run\.py|localhost\.run|localtunnel' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Start-Sleep -Seconds 2
}

function Wait-ForPort([int]$port) {
  for ($i = 0; $i -lt 30; $i++) {
    $listener = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -eq $port }
    if ($listener) { return }
    Start-Sleep -Seconds 1
  }
  throw "Nothing is listening on port $port."
}

function Wait-ForUrl([string]$log, [string[]]$patterns, [string[]]$exclude = @()) {
  for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    $hits = @()
    foreach ($pattern in $patterns) {
      $found = Select-String -Path $log -Pattern $pattern -ErrorAction SilentlyContinue |
        ForEach-Object { $_.Matches[0].Value }
      if ($found) { $hits += $found }
    }
    $clean = @()
    foreach ($hit in $hits) {
      $skip = $false
      foreach ($bad in $exclude) { if ($hit -match $bad) { $skip = $true; break } }
      if (-not $skip) { $clean += $hit }
    }
    if ($clean.Count -gt 0) { return @($clean)[-1] }
  }
  return $null
}

function Start-Tunnel([string]$name, [int]$port) {
  $cfErr = Join-Path $tmp "cf-$name.err"
  $cfOut = Join-Path $tmp "cf-$name.out"
  Remove-Item -Force -ErrorAction SilentlyContinue $cfErr, $cfOut

  $cfProc = Start-Process -FilePath $cf `
    -ArgumentList "tunnel --protocol http2 --url http://127.0.0.1:$port" `
    -RedirectStandardOutput $cfOut -RedirectStandardError $cfErr -PassThru

  $url = Wait-ForUrl $cfErr @('https://([a-z0-9-]+)\.trycloudflare\.com') @('^https://(api|www|developers)\.trycloudflare\.com$')
  if ($url) {
    Write-Host "      cloudflared: $url"
    return $url
  }

  Stop-Process -Id $cfProc.Id -Force -ErrorAction SilentlyContinue
  Write-Host "      cloudflared unavailable; falling back to localtunnel..."

  $ltErr = Join-Path $tmp "lt-$name.err"
  $ltOut = Join-Path $tmp "lt-$name.out"
  Remove-Item -Force -ErrorAction SilentlyContinue $ltErr, $ltOut

  $ltProc = Start-Process -FilePath $lt -ArgumentList "--port $port" `
    -RedirectStandardOutput $ltOut -RedirectStandardError $ltErr -PassThru

  $url = Wait-ForUrl $ltOut @('https://[a-z0-9-]+\.loca\.lt')
  if (-not $url) { $url = Wait-ForUrl $ltErr @('https://[a-z0-9-]+\.loca\.lt') }
  if ($url) {
    Write-Host "      localtunnel: $url"
    return $url
  }

  Stop-Process -Id $ltProc.Id -Force -ErrorAction SilentlyContinue
  throw "No tunnel URL found for $name. Check internet connectivity and retry."
}

Write-Host "[1/6] Stopping stale servers/tunnels..."
Stop-Stale

Write-Host "[2/6] Starting backend on 127.0.0.1:8002..."
$b = Start-Process -FilePath $python -ArgumentList "run.py" -WorkingDirectory $backend `
      -RedirectStandardOutput (Join-Path $tmp "backend.log") -RedirectStandardError (Join-Path $tmp "backend.err") -PassThru
Write-Host "      backend PID $($b.Id)"
Wait-ForPort 8002

Write-Host "[3/6] Publishing backend tunnel..."
$backendUrl = Start-Tunnel "backend" 8002

Write-Host "[4/6] Pointing frontend at public backend and rebuilding..."
Set-Content -Path (Join-Path $frontend ".env.local") -Value @(
  "NEXT_PUBLIC_API_URL=$backendUrl"
  "NEXT_PUBLIC_API_PORT=8002"
  "NEXT_PUBLIC_SITE_URL=https://clipforge-ai-flame.vercel.app"
)
Push-Location $frontend
npm run build
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Frontend build failed (exit $LASTEXITCODE)" }
Pop-Location

$sa = Join-Path $frontend ".next\standalone"
$saPublic = Join-Path $sa "public"
$saStatic = Join-Path $sa ".next\static"
New-Item -ItemType Directory -Force $saPublic | Out-Null
New-Item -ItemType Directory -Force $saStatic | Out-Null
Copy-Item -Path (Join-Path $frontend "public\*") -Destination $saPublic -Recurse -Force
Copy-Item -Path (Join-Path $frontend ".next\static\*") -Destination $saStatic -Recurse -Force
if (Test-Path (Join-Path $frontend ".next\BUILD_ID")) {
  Copy-Item -Force (Join-Path $frontend ".next\BUILD_ID") (Join-Path $sa ".next\BUILD_ID")
}

Write-Host "[5/6] Starting frontend on 127.0.0.1:3001..."
$env:PORT = "3001"
$env:HOSTNAME = "127.0.0.1"
$f = Start-Process -FilePath $node -ArgumentList "server.js" -WorkingDirectory $sa `
      -RedirectStandardOutput (Join-Path $tmp "frontend.log") -RedirectStandardError (Join-Path $tmp "frontend.err") -PassThru
Write-Host "      frontend PID $($f.Id)"
Wait-ForPort 3001

Write-Host "[6/6] Publishing frontend tunnel..."
$frontendUrl = Start-Tunnel "frontend" 3001

$summary = "ClipForge AI live URLs`nFrontend: $frontendUrl`nBackend:  $backendUrl`nUpdated:  $(Get-Date -Format o)`n"
Set-Content -Path (Join-Path $root "LIVE_URLS.txt") -Value $summary
Write-Host ""
Write-Host $summary
Write-Host "Saved to: $(Join-Path $root 'LIVE_URLS.txt')"
