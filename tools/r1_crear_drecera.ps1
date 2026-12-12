# JO-17 · Crea dues dreceres a l'escriptori: «MuscleDecode» i «MuscleDecode (demo)».
# Obren l'iniciador sense consola (pyw.exe). Es pot executar des d'una carpeta amb espais o accents.
#   powershell -ExecutionPolicy Bypass -File tools\r1_crear_drecera.ps1
# Amb una configuració local (fora del repositori, p. ex. MuscleMap i exportació autoritzada):
#   powershell -ExecutionPolicy Bypass -File tools\r1_crear_drecera.ps1 -Config C:\ruta\local.yaml
param([string]$Config = "")
$ErrorActionPreference = "Stop"
$arrel = Split-Path -Parent $PSScriptRoot
$pyw = (Get-Command pyw.exe -ErrorAction SilentlyContinue).Source
if (-not $pyw) { throw "No s'ha trobat pyw.exe: instal·la Python 3.12 amb el llançador «py»." }
$iniciador = Join-Path $PSScriptRoot "r1_MuscleDecode.pyw"
$extra = ""
if ($Config) {
    if (-not (Test-Path -LiteralPath $Config)) { throw "No existeix la configuració local indicada." }
    $extra = ' --config "' + (Resolve-Path -LiteralPath $Config).Path + '"'
}
$escriptori = [Environment]::GetFolderPath("Desktop")
$shell = New-Object -ComObject WScript.Shell
foreach ($d in @(@{Nom = "MuscleDecode"; Args = $extra}, @{Nom = "MuscleDecode (demo)"; Args = " --demo --demo-compartiments" + $extra})) {
    $lnk = $shell.CreateShortcut((Join-Path $escriptori ($d.Nom + ".lnk")))
    $lnk.TargetPath = $pyw
    $lnk.Arguments = '"' + $iniciador + '"' + $d.Args
    $lnk.WorkingDirectory = $arrel
    $lnk.IconLocation = "$pyw,0"
    $lnk.Description = "MuscleDecode: carpeta DICOM d'un pacient -> anàlisi -> revisió -> informe PDF"
    $lnk.Save()
    Write-Host "Drecera creada: $($d.Nom)"
}
