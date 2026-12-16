# make_release.ps1 - package RoboDrop for release: the portable zip
# and the Inno Setup installer.
#
# Run from the repo root (the folder this script lives in):
#   powershell -ExecutionPolicy Bypass -File .\make_release.ps1
#
# Unlike LosslessCutter there is no published release to take a
# binary skeleton from yet, so this script assembles
# dist\RoboDrop itself: the CPython embeddable package matching
# your Python 3.12 (downloaded once into build-cache), PySide6
# installed into Lib\site-packages with pip, the current src\ code
# in app\, and RoboDrop.exe compiled from launcher.cs with the C#
# compiler that ships with Windows. If dist\RoboDrop already has
# the runtime, it is reused and only the app code is swapped in -
# that swap runs on every invocation, so a build never packages
# stale code. Delete dist\RoboDrop to force a fresh runtime.
#
# Outputs:
#   RoboDrop-<version>-portable.zip  (repo root)
#   RoboDrop-<version>-setup.exe  (repo root)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root

function Fail($msg) {
    Write-Host "ERROR: $msg" -ForegroundColor Red
    exit 1
}

# --- version (single source of truth: the package __init__) ---
$init = Get-Content "src\robodrop\__init__.py" -Raw
if ($init -notmatch '__version__\s*=\s*"([^"]+)"') {
    Fail "could not read __version__ from src\robodrop\__init__.py"
}
$ver = $Matches[1]
Write-Host "Packaging RoboDrop $ver"

# --- find Python (same lookup as LosslessCutter) ---
$candidates = @()
if ($env:VIRTUAL_ENV) { $candidates += Join-Path $env:VIRTUAL_ENV "Scripts\python.exe" }
$candidates += Join-Path $root ".venv\Scripts\python.exe"
$candidates += Join-Path $root "venv\Scripts\python.exe"
$glob = Get-ChildItem (Join-Path $root "*\Scripts\python.exe") -ErrorAction SilentlyContinue |
    Select-Object -First 1
if ($glob) { $candidates += $glob.FullName }
$candidates += Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
$cmdPy = Get-Command python.exe -ErrorAction SilentlyContinue
if ($cmdPy) { $candidates += $cmdPy.Source }
$py = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $py) {
    Fail "no Python found (looked in VIRTUAL_ENV, .venv, venv, and PATH). Create the venv from the README first."
}
Write-Host "Using Python: $py"
$pyVer = & $py -c "import sys; print('%d.%d.%d' % sys.version_info[:3])"
if ($LASTEXITCODE -ne 0 -or -not $pyVer) { Fail "could not read the Python version." }
$pyVer = ($pyVer | Select-Object -Last 1).Trim()
if ($pyVer -notmatch '^3\.12\.') {
    Fail "Python 3.12 is required to build the portable (found $pyVer). Use the venv from the README."
}
$is64 = (& $py -c "import sys; print(int(sys.maxsize > 2**32))" | Select-Object -Last 1).Trim()
if ($is64 -ne "1") {
    Fail "64-bit Python 3.12 is required to build the portable (found 32-bit at $py)."
}
# 3.12.10 was the last 3.12 release with Windows binaries;
# 3.12.11+ are source-only security releases, so their
# embeddable zip does not exist. Cap the embeddable at
# 3.12.10 - the 3.12 ABI is stable across micro releases.
$embedVer = $pyVer
if ([version]$pyVer -gt [version]"3.12.10") { $embedVer = "3.12.10" }

# --- icon (the .iss references it; it is generated, not kept in git) ---
# Regenerated on every build so an icon change in the code can
# never ship a stale generated file.
$icon = Join-Path $root "src\robodrop\icon.ico"
Write-Host "Generating icon.ico..."
& $py tools\make_icon.py
if ($LASTEXITCODE -ne 0) {
    Fail "tools\make_icon.py failed. Is PySide6 installed in that Python? Run: pip install -r requirements.txt"
}
if (-not (Test-Path $icon)) {
    Fail "tools\make_icon.py ran but src\robodrop\icon.ico still does not exist."
}

# --- assemble dist\RoboDrop ---
$dist = Join-Path $root "dist\RoboDrop"
$sitePackages = Join-Path $dist "Lib\site-packages"
if (-not (Test-Path (Join-Path $dist "pythonw.exe"))) {
    Write-Host "dist\RoboDrop runtime not found - assembling it..."
    $cacheDir = Join-Path $root "build-cache"
    if (-not (Test-Path $cacheDir)) { New-Item -ItemType Directory $cacheDir | Out-Null }
    $embed = Join-Path $cacheDir "python-$embedVer-embed-amd64.zip"
    if (-not (Test-Path $embed)) {
        $embedUrl = "https://www.python.org/ftp/python/$embedVer/python-$embedVer-embed-amd64.zip"
        Write-Host "Downloading the CPython $embedVer embeddable package (one time)..."
        & curl.exe -L -f -o "$embed.tmp" $embedUrl
        if ($LASTEXITCODE -ne 0) { Fail "embeddable Python download failed: $embedUrl" }
        Move-Item "$embed.tmp" $embed -Force
    }
    if (Test-Path $dist) { Remove-Item $dist -Recurse -Force }
    New-Item -ItemType Directory $dist -Force | Out-Null
    & tar.exe -xf $embed -C $dist
    if ($LASTEXITCODE -ne 0) { Fail "embeddable Python extraction failed." }
    if (-not (Test-Path (Join-Path $dist "pythonw.exe"))) {
        Fail "embeddable Python extracted but dist\RoboDrop\pythonw.exe is missing."
    }
}

# Path configuration for the embedded interpreter.
$pth = Join-Path $dist "python312._pth"
Set-Content -Path $pth -Encoding Ascii -Value @(
    "python312.zip", ".", "Lib\site-packages", "app"
)

# PySide6 into the portable (only when missing; delete
# dist\RoboDrop to refresh the runtime and its packages).
if (-not (Test-Path (Join-Path $sitePackages "PySide6"))) {
    Write-Host "Installing PySide6 into the portable..."
    & $py -m pip install --disable-pip-version-check --target $sitePackages -r requirements.txt
    if ($LASTEXITCODE -ne 0) { Fail "pip install into the portable failed." }
    if (-not (Test-Path (Join-Path $sitePackages "PySide6"))) {
        Fail "pip ran but PySide6 is missing from the portable."
    }
}

# Swap in the current code. This runs on EVERY build, not only on a
# fresh runtime: reusing an existing dist\ without swapping would
# package whatever code the folder already held.
$appTarget = Join-Path $dist "app\robodrop"
if (Test-Path $appTarget) { Remove-Item $appTarget -Recurse -Force }
New-Item -ItemType Directory (Join-Path $dist "app") -Force | Out-Null
Copy-Item (Join-Path $root "src\robodrop") $appTarget -Recurse
Get-ChildItem $appTarget -Recurse -Directory -Filter "__pycache__" |
    Remove-Item -Recurse -Force
# The icon files are build inputs (launcher/installer), not
# runtime files; the window icon is drawn in code.
Remove-Item (Join-Path $appTarget "icon.png") -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $appTarget "icon.ico") -Force -ErrorAction SilentlyContinue
Copy-Item (Join-Path $root "README.md") (Join-Path $dist "README.md") -Force
Copy-Item (Join-Path $root "LICENSE") (Join-Path $dist "LICENSE") -Force
Write-Host "Current src code swapped in."

# Launcher exe, compiled with the C# compiler that ships with
# Windows. Recompiled on every build so it never goes stale.
$csc = @(
    "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
    "$env:WINDIR\Microsoft.NET\Framework\v4.0.30319\csc.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $csc) {
    $cmd = Get-Command csc.exe -ErrorAction SilentlyContinue
    if ($cmd) { $csc = $cmd.Source }
}
if (-not $csc) {
    Fail "csc.exe (the C# compiler that ships with Windows) not found."
}
# The Forms reference lives with the .NET Framework compiler;
# a csc.exe found on PATH (e.g. the .NET SDK's) may not have
# it beside it, so look in the Framework folders explicitly.
$formsDll = @(
    "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\System.Windows.Forms.dll",
    "$env:WINDIR\Microsoft.NET\Framework\v4.0.30319\System.Windows.Forms.dll",
    (Join-Path (Split-Path $csc) "System.Windows.Forms.dll")
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $formsDll) {
    Fail "System.Windows.Forms.dll not found (looked in the .NET Framework folders and next to csc.exe)."
}
Write-Host "Compiling RoboDrop.exe with $csc ..."
& $csc /nologo /target:winexe "/out:$(Join-Path $dist 'RoboDrop.exe')" `
    "/win32icon:$icon" "/reference:$formsDll" (Join-Path $root "launcher.cs")
if ($LASTEXITCODE -ne 0) { Fail "launcher compile failed." }
if (-not (Test-Path (Join-Path $dist "RoboDrop.exe"))) {
    Fail "launcher compiled but dist\RoboDrop\RoboDrop.exe is missing."
}
# Sweep bytecode everywhere in dist, not just app\robodrop:
# test-launching dist\RoboDrop\RoboDrop.exe leaves __pycache__
# under Lib\site-packages too, and it must not ship.
Get-ChildItem $dist -Recurse -Directory -Filter "__pycache__" |
    Remove-Item -Recurse -Force
Write-Host "dist\RoboDrop ready."

# --- portable zip (the RoboDrop folder at the zip root) ---
$zip = Join-Path $root "RoboDrop-$ver-portable.zip"
Write-Host "Zipping $zip ..."
Compress-Archive -Path $dist -DestinationPath $zip -Force

# --- installer ---
$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { $iscc = $cmd.Source }
}
if (-not $iscc) {
    Fail "ISCC.exe (Inno Setup 6) not found - install Inno Setup or add it to PATH. The portable zip was still built."
}
Write-Host "Building installer with $iscc ..."
& $iscc "/DMyAppVersion=$ver" (Join-Path $root "robodrop.iss")
if ($LASTEXITCODE -ne 0) { Fail "Inno Setup compile failed." }

$setup = Join-Path $root "RoboDrop-$ver-setup.exe"
if (-not (Test-Path $setup)) {
    Fail "installer output not found at $setup"
}

# --- summary ---
foreach ($f in @($zip, $setup)) {
    $item = Get-Item $f
    Write-Host ("{0}  ({1:N1} MB)" -f $item.FullName, ($item.Length / 1MB))
}
Write-Host "Done."
