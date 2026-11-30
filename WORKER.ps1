# ClipForge AI silent background worker.
# Runs the FastAPI backend plus a public tunnel, and repoints Vercel when the
# tunnel URL changes. Designed to be launched by a hidden Scheduled Task.

$ErrorActionPreference = "Stop"

$root       = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend    = Join-Path $root "backend"
$frontend   = Join-Path $root "frontend"
$stateDir   = Join-Path $env:LOCALAPPDATA "ClipForgeAI"
$liveFile   = Join-Path $root "LIVE_URLS.txt"
$lastUrlFile= Join-Path $stateDir "last-api-url.txt"
$workerLog  = Join-Path $stateDir "worker.log"
$cfOut      = Join-Path $stateDir "cloudflared.out"
$cfErr      = Join-Path $stateDir "cloudflared.err"
$ltOut      = Join-Path $stateDir "localtunnel.out"
$ltErr      = Join-Path $stateDir "localtunnel.err"
$backendOut = Join-Path $stateDir "backend.out"
$backendErr = Join-Path $stateDir "backend.err"
$configFile = Join-Path $stateDir "config.json"
$siteUrl    = "https://clipforge-ai-flame.vercel.app"

New-Item -ItemType Directory -Force $stateDir | Out-Null
$env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")

$node    = "C:\Program Files\nodejs\node.exe"
$cf      = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
$ltJs    = Join-Path $env:APPDATA "npm\node_modules\localtunnel\bin\lt.js"
$pythonw = Join-Path $backend ".venv\Scripts\pythonw.exe"

function Log([string]$message) {
  $line = "$(Get-Date -Format o) $message"
  Add-Content -Path $workerLog -Value $line -ErrorAction SilentlyContinue
}

function Test-Port([int]$port) {
  return [bool](Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -eq $port })
}

function Wait-Port([int]$port, [int]$seconds) {
  $deadline = (Get-Date).AddSeconds($seconds)
  while ((Get-Date) -lt $deadline) {
    if (Test-Port $port) { return $true }
    Start-Sleep -Seconds 1
  }
  return $false
}

function Stop-Matching([string]$pattern, [int[]]$except = @()) {
  Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -match $pattern -and $_.ProcessId -notin $except } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

function Wait-TunnelUrl([string]$log, [int]$seconds, [string]$kind) {
  $deadline = (Get-Date).AddSeconds($seconds)
  $pattern = if ($kind -eq "cloudflared") {
    'https://[a-z0-9-]+\.trycloudflare\.com'
  } else {
    'https://[a-z0-9-]+\.loca\.lt'
  }
  while ((Get-Date) -lt $deadline) {
    if (Test-Path $log) {
      $hits = @(Select-String -Path $log -Pattern $pattern -ErrorAction SilentlyContinue |
        ForEach-Object { $_.Matches[0].Value } |
        Where-Object { $_ -notmatch '^https://(api|www|developers)\.trycloudflare\.com$' })
      if ($hits.Count -gt 0) { return $hits[-1] }
    }
    Start-Sleep -Seconds 1
  }
  return $null
}

function Write-LiveFile([string]$backendUrl) {
  $summary = @(
    "ClipForge AI live URLs"
    "Frontend: $siteUrl"
    "Backend:  $backendUrl"
    "Updated:  $(Get-Date -Format o)"
  )
  Set-Content -Path $liveFile -Value $summary
  Set-Content -Path (Join-Path $frontend ".env.local") -Value @(
    "NEXT_PUBLIC_API_URL=$backendUrl"
    "NEXT_PUBLIC_API_PORT=8002"
    "NEXT_PUBLIC_SITE_URL=$siteUrl"
  )
}

function Get-VercelToken {
  if ($env:CLIPFORGE_VERCEL_TOKEN) { return $env:CLIPFORGE_VERCEL_TOKEN }
  if (Test-Path $configFile) {
    try {
      $config = Get-Content -Path $configFile -Raw | ConvertFrom-Json
      if ($config.vercelToken) { return $config.vercelToken }
    } catch {}
  }
  return $null
}

function Publish-ApiUrl([string]$backendUrl) {
  Write-LiveFile $backendUrl
  $last = ""
  if (Test-Path $lastUrlFile) { $last = (Get-Content -Path $lastUrlFile -Raw -ErrorAction SilentlyContinue).Trim() }
  if ($last -eq $backendUrl) {
    Log "Tunnel URL unchanged: $backendUrl"
    return
  }

  $token = Get-VercelToken
  if (-not $token) {
    Log "No Vercel token configured; live file updated but Vercel was not repointed."
    return
  }

  Log "Publishing new backend URL to Vercel: $backendUrl"
  $previousPreference = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    Push-Location $frontend
    $removeOutput = & vercel env rm NEXT_PUBLIC_API_URL production --confirm-name NEXT_PUBLIC_API_URL --token $token 2>&1
    $removeExit = $LASTEXITCODE
    $addOutput = $backendUrl | & vercel env add NEXT_PUBLIC_API_URL production --token $token 2>&1
    $addExit = $LASTEXITCODE
    $deployOutput = & vercel --prod --yes --token $token 2>&1
    $deployExit = $LASTEXITCODE
    Pop-Location
    Log "vercel env rm exit=$removeExit :: $((($removeOutput | Out-String).Trim()) -replace '\s+', ' ')"
    Log "vercel env add exit=$addExit :: $((($addOutput | Out-String).Trim()) -replace '\s+', ' ')"
    Log "vercel deploy exit=$deployExit :: $((($deployOutput | Out-String).Trim()) -replace '\s+', ' ')"
    if ($addExit -ne 0 -or $deployExit -ne 0) { throw "Vercel CLI failed (add=$addExit deploy=$deployExit)" }
    Set-Content -Path $lastUrlFile -Value $backendUrl
    Log "Vercel redeployed with $backendUrl"
  } catch {
    Pop-Location
    Log "Vercel publish failed: $($_.Exception.Message)"
  } finally {
    $ErrorActionPreference = $previousPreference
  }
}

function Ensure-Backend {
  if (Test-Port 8002) { return }
  Log "Starting backend worker on 127.0.0.1:8002"
  foreach ($path in @($backendOut, $backendErr)) { Remove-Item -Force $path -ErrorAction SilentlyContinue }
  if (-not (Test-Path $pythonw)) { throw "pythonw.exe missing at $pythonw" }
  Start-Process -FilePath $pythonw -ArgumentList 'run.py' -WorkingDirectory $backend `
    -RedirectStandardOutput $backendOut -RedirectStandardError $backendErr -WindowStyle Hidden | Out-Null
  if (-not (Wait-Port 8002 30)) { throw "Backend did not open port 8002. Check $backendErr" }
  Log "Backend is listening on 8002"
}

function Start-Tunnel {
  Log "Starting public tunnel"
  Stop-Matching 'cloudflared\.exe.*127\.0\.0\.1:8002|lt\.js.*--port 8002' @($PID)
  foreach ($path in @($cfOut, $cfErr, $ltOut, $ltErr)) { Remove-Item -Force $path -ErrorAction SilentlyContinue }

  if (Test-Path $cf) {
    $cfProc = Start-Process -FilePath $cf `
      -ArgumentList @("tunnel", "--protocol", "http2", "--url", "http://127.0.0.1:8002") `
      -RedirectStandardOutput $cfOut -RedirectStandardError $cfErr -PassThru -WindowStyle Hidden
    $url = Wait-TunnelUrl $cfErr 25 "cloudflared"
    if ($url) {
      Log "cloudflared tunnel ready: $url"
      return @{ ProcessId = $cfProc.Id; Url = $url }
    }
    Stop-Process -Id $cfProc.Id -Force -ErrorAction SilentlyContinue
    Log "cloudflared quick tunnel unavailable; trying localtunnel"
  }

  if (-not (Test-Path $node) -or -not (Test-Path $ltJs)) {
    throw "Neither cloudflared nor localtunnel is available."
  }

  $ltProc = Start-Process -FilePath $node `
    -ArgumentList @("`"$ltJs`"", "--port", "8002", "--subdomain", "clipforge-ai-worker") `
    -RedirectStandardOutput $ltOut -RedirectStandardError $ltErr -PassThru -WindowStyle Hidden
  $url = Wait-TunnelUrl $ltOut 25 "localtunnel"
  if (-not $url) { $url = Wait-TunnelUrl $ltErr 10 "localtunnel" }
  if ($url) {
    Log "localtunnel ready: $url"
    return @{ ProcessId = $ltProc.Id; Url = $url }
  }

  Stop-Process -Id $ltProc.Id -Force -ErrorAction SilentlyContinue
  Log "Fixed localtunnel subdomain unavailable; using a random subdomain"
  $ltProc = Start-Process -FilePath $node `
    -ArgumentList @("`"$ltJs`"", "--port", "8002") `
    -RedirectStandardOutput $ltOut -RedirectStandardError $ltErr -PassThru -WindowStyle Hidden
  $url = Wait-TunnelUrl $ltOut 30 "localtunnel"
  if (-not $url) { $url = Wait-TunnelUrl $ltErr 10 "localtunnel" }
  if (-not $url) { throw "No tunnel URL was found. Check $ltErr" }
  Log "localtunnel ready: $url"
  return @{ ProcessId = $ltProc.Id; Url = $url }
}

Log "ClipForge worker started (PID $PID)"
try {
  Ensure-Backend
  $tunnel = Start-Tunnel
  Publish-ApiUrl $tunnel.Url

  while ($true) {
    Start-Sleep -Seconds 20
    try {
      if (-not (Test-Port 8002)) {
        Log "Backend port disappeared; restarting"
        Ensure-Backend
      }
      $alive = Get-Process -Id $tunnel.ProcessId -ErrorAction SilentlyContinue
      if (-not $alive) {
        Log "Tunnel process exited; restarting"
        $tunnel = Start-Tunnel
        Publish-ApiUrl $tunnel.Url
      }
    } catch {
      Log "Worker loop error: $($_.Exception.Message)"
    }
  }
} catch {
  Log "FATAL: $($_.Exception.Message)"
  throw
}
