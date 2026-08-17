$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

$BuildDeps = Join-Path $ProjectDir ".build_deps"
python -m pip install --target $BuildDeps -r requirements.txt
$env:PYTHONPATH = $BuildDeps
$PythonBase = python -c "import sys; print(sys.base_prefix)"
$env:TCL_LIBRARY = Join-Path $PythonBase "tcl\tcl8.6"
$env:TK_LIBRARY = Join-Path $PythonBase "tcl\tk8.6"
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "简配单" app.py

Write-Host ""
Write-Host "Build complete: $ProjectDir\dist\简配单.exe" -ForegroundColor Green
