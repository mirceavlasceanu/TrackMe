param(
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"

Write-Host "[1/5] Cleaning previous artifacts..."
Remove-Item -Recurse -Force dist, build, dist_installer -ErrorAction SilentlyContinue

Write-Host "[2/5] Installing runtime/build dependencies..."
python -m pip install -r requirements-runtime.txt

if (-not $SkipTests) {
    Write-Host "[3/5] Running tests before packaging..."
    if (Test-Path .venv\Scripts\python.exe) {
        .\.venv\Scripts\python.exe -m pytest -q
    }
    else {
        python -m pytest -q
    }
}
else {
    Write-Host "[3/5] Skipping tests as requested..."
}

Write-Host "[4/5] Building standalone app with PyInstaller..."
pyinstaller installer/trackme.spec --noconfirm

Write-Host "[5/5] Building installer with Inno Setup..."
$isccCandidates = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles}\Inno Setup 6\ISCC.exe"
)
$iscc = $isccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    throw "Inno Setup 6 not found. Checked: $($isccCandidates -join ', ')"
}
& $iscc installer/TrackMe.iss

Write-Host "Done. Installer output is in dist_installer/."
