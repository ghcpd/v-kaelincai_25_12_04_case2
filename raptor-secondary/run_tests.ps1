param()
$ErrorActionPreference = "Stop"
$ROOT = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path $ROOT ".venv"
if (Test-Path $venv) {
  $activate = Join-Path $venv "Scripts/Activate.ps1"
  if (Test-Path $activate) { . $activate }
}
python -m pytest -q
