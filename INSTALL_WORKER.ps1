# Install the silent ClipForge AI background worker as a Windows Scheduled Task.
# Run once: powershell -ExecutionPolicy Bypass -File "...\INSTALL_WORKER.ps1"

$ErrorActionPreference = "Stop"

$root      = Split-Path -Parent $MyInvocation.MyCommand.Path
$worker    = Join-Path $root "WORKER.ps1"
$taskName  = "ClipForgeAI-Worker"
$stateDir  = Join-Path $env:LOCALAPPDATA "ClipForgeAI"
$config    = Join-Path $stateDir "config.json"

New-Item -ItemType Directory -Force $stateDir | Out-Null
if (-not (Test-Path $worker)) { throw "WORKER.ps1 not found at $worker" }

if (-not (Test-Path $config)) {
  if ($env:CLIPFORGE_VERCEL_TOKEN) {
    @{ vercelToken = $env:CLIPFORGE_VERCEL_TOKEN } | ConvertTo-Json | Set-Content -Path $config
  } else {
    Write-Warning "No Vercel token file yet. Create $config with: { `"vercelToken`": `"YOUR_TOKEN`" }"
  }
}

$arguments = "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$worker`""
$action    = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arguments
$trigger   = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings  = New-ScheduledTaskSettingsSet `
  -Hidden `
  -MultipleInstances IgnoreNew `
  -RestartCount 5 `
  -RestartInterval (New-TimeSpan -Minutes 1) `
  -ExecutionTimeLimit ([TimeSpan]::Zero) `
  -AllowStartIfOnBatteries `
  -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName $taskName

$task = Get-ScheduledTask -TaskName $taskName
Write-Host "Installed $taskName (state: $($task.State))."
Write-Host "Logs: $(Join-Path $stateDir 'worker.log')"
Write-Host "URLs: $(Join-Path $root 'LIVE_URLS.txt')"
