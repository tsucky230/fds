# Starts Windows Sandbox with winget set up automatically (runs setup-winget.ps1 at logon).
# A .wsb file needs an absolute host path, so it is generated here instead of being checked in.
#
# Usage (on the host): scripts/sandbox/launch-sandbox.ps1 [-SkipInstall]
#   -SkipInstall: only make winget available, do not install fds

param([switch]$SkipInstall)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command WindowsSandbox.exe -ErrorAction SilentlyContinue)) {
    Write-Error 'Windows Sandbox is not enabled. Enable the "Windows Sandbox" optional feature and reboot.'
}

# A running sandbox ignores a new config (the new window just attaches to it), so the LogonCommand would not run.
if (Get-Process WindowsSandboxServer, WindowsSandboxRemoteSession -ErrorAction SilentlyContinue) {
    Write-Error 'Windows Sandbox is already running. Close it first, otherwise this configuration is ignored.'
}

$hostDir = $PSScriptRoot   # shared read-only into the sandbox
$logDir = Join-Path $env:TEMP 'fds-sandbox-log'   # writable; the sandbox writes its transcript here
New-Item -ItemType Directory -Force $logDir | Out-Null
Remove-Item (Join-Path $logDir 'setup.log') -ErrorAction SilentlyContinue
$extra = if ($SkipInstall) { ' -SkipInstall' } else { '' }
$ps = 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'
$command = "$ps -NoExit -ExecutionPolicy Bypass -File C:\SandboxTools\setup-winget.ps1$extra"

$wsb = @"
<Configuration>
  <Networking>Enable</Networking>
  <MappedFolders>
    <MappedFolder>
      <HostFolder>$hostDir</HostFolder>
      <SandboxFolder>C:\SandboxTools</SandboxFolder>
      <ReadOnly>true</ReadOnly>
    </MappedFolder>
    <MappedFolder>
      <HostFolder>$logDir</HostFolder>
      <SandboxFolder>C:\SandboxLog</SandboxFolder>
      <ReadOnly>false</ReadOnly>
    </MappedFolder>
  </MappedFolders>
  <LogonCommand>
    <Command>$command</Command>
  </LogonCommand>
</Configuration>
"@

$wsbPath = Join-Path $env:TEMP 'fds-winget.wsb'
[System.IO.File]::WriteAllText($wsbPath, $wsb, (New-Object System.Text.UTF8Encoding($false)))   # no BOM
Write-Host "Starting Windows Sandbox with $wsbPath"
Start-Process WindowsSandbox.exe -ArgumentList "`"$wsbPath`""
