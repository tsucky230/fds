# Runs INSIDE Windows Sandbox: installs winget (App Installer) and then installs fds with it.
# Windows Sandbox ships without a working winget, so we bootstrap it from Microsoft's official sources.
# Normally started by launch-sandbox.ps1 through the sandbox LogonCommand.
#
# Usage (inside the sandbox): powershell -ExecutionPolicy Bypass -File setup-winget.ps1 [-PackageId <id>] [-SkipInstall]
# Exit codes: 0 = winget works (and the package installed unless -SkipInstall), 1 = failed

param(
    [string]$PackageId = 'QraftNodeKyoto.fds',
    [switch]$SkipInstall
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest is very slow with the progress bar

# launch-sandbox.ps1 maps a writable host folder here so the host can read what happened.
if (Test-Path 'C:\SandboxLog') { Start-Transcript -Path 'C:\SandboxLog\setup.log' -Force | Out-Null }

$work = Join-Path $env:TEMP 'winget-bootstrap'
New-Item -ItemType Directory -Force $work | Out-Null

# Bundle and dependency zip come from the same winget-cli release, so the framework versions match
# (e.g. winget 1.29+ needs Microsoft.WindowsAppRuntime.1.8, which older hand-picked packages lack).
$base = 'https://github.com/microsoft/winget-cli/releases/latest/download'
$bundle = Join-Path $work 'winget.msixbundle'
$depZip = Join-Path $work 'deps.zip'
$depDir = Join-Path $work 'deps'

try {
    Write-Host '[1/3] Downloading winget and its dependencies (about 300 MB) ...'
    Invoke-WebRequest -Uri "$base/Microsoft.DesktopAppInstaller_8wekyb3d8bbwe.msixbundle" -OutFile $bundle -UseBasicParsing
    Invoke-WebRequest -Uri "$base/DesktopAppInstaller_Dependencies.zip" -OutFile $depZip -UseBasicParsing
    Expand-Archive -Path $depZip -DestinationPath $depDir -Force

    $deps = Get-ChildItem $depDir -Recurse -Filter *.appx | Where-Object { $_.FullName -match '[\\/]x64[\\/]' }
    if (-not $deps) { throw 'No x64 dependency packages found in the dependency zip' }

    Write-Host "[2/3] Installing winget with $($deps.Count) dependency packages ..."
    Add-AppxPackage -Path $bundle -DependencyPath $deps.FullName

    # The winget alias appears in WindowsApps a few seconds after registration.
    $winget = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\winget.exe'
    for ($i = 0; $i -lt 30 -and -not (Test-Path $winget); $i++) { Start-Sleep -Seconds 2 }
    if (-not (Test-Path $winget)) { throw "winget.exe did not appear at $winget" }

    Write-Host '[3/3] Checking winget ...'
    & $winget --version | Out-String | Write-Host   # Out-String so the transcript records it
    if ($LASTEXITCODE -ne 0) { throw "winget --version failed (exit $LASTEXITCODE)" }
    & $winget source update | Out-Null   # first run needs the source index

    if (-not $SkipInstall) {
        Write-Host "Installing $PackageId ..."
        & $winget install --id $PackageId --source winget --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) { throw "winget install failed (exit $LASTEXITCODE)" }

        # The command alias is not on this session's PATH yet, so call the link directly.
        $link = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\fds.exe'
        if (Test-Path $link) {
            & $link --version | Out-String | Write-Host
            Write-Host "fds exit code: $LASTEXITCODE"
        } else {
            Write-Host "Installed, but $link was not found (the package id may not be fds)."
        }
    }
    Write-Host 'DONE: winget is ready. Open a new terminal to use it by name.'
    exit 0
}
catch {
    Write-Host "FAILED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
