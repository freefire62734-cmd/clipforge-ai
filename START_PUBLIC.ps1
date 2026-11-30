# Start/restart the silent ClipForge AI background worker.
# The worker survives closed terminals and OpenCode because it is a Windows
# Scheduled Task. For the old visible manual stack, use START_PUBLIC_LOCAL.ps1.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$installer = Join-Path $root "INSTALL_WORKER.ps1"
$live = Join-Path $root "LIVE_URLS.txt"

& powershell -ExecutionPolicy Bypass -NoProfile -File $installer

$deadline = (Get-Date).AddSeconds(90)
while ((Get-Date) -lt $deadline) {
  if (Test-Path $live) {
    $text = Get-Content -Path $live -Raw
    if ($text -match 'https://[a-z0-9-]+\.(trycloudflare\.com|loca\.lt)') { break }
  }
  Start-Sleep -Seconds 2
}

Write-Host ""
Write-Host "ClipForge AI worker is running in the background."
if (Test-Path $live) { Get-Content -Path $live }
