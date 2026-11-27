# Compila Venus en Windows como un unico ejecutable: dist\Venus.exe
#
# Uso (PowerShell en esta carpeta):
#   .\compilar.ps1
#
# Si Windows bloquea scripts:
#   powershell -ExecutionPolicy Bypass -File .\compilar.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$Venv = ".venv-compilar"
if (-not (Test-Path "$Venv\Scripts\python.exe")) {
    Write-Host "== Creando entorno de compilacion en $Venv =="
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.14 -c "import sys" 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            & py -3.14 -m venv $Venv
        } else {
            & py -3 -m venv $Venv
        }
    } else {
        & python -m venv $Venv
    }
}

Write-Host "== Instalando dependencias y PyInstaller =="
& "$Venv\Scripts\python.exe" -m pip install --upgrade pip
& "$Venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller

Write-Host "== Compilando =="
& "$Venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean venus.spec

Write-Host ""
Write-Host "Listo: $PSScriptRoot\dist\Venus.exe"
