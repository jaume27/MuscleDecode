# JO-17 · Crea dues dreceres a l'escriptori: «MuscleDecode» i «MuscleDecode (demo)».
# Obren l'iniciador sense consola (pyw.exe). Es pot executar des d'una carpeta amb espais o accents.
#   powershell -ExecutionPolicy Bypass -File tools\r1_crear_drecera.ps1
$ErrorActionPreference = "Stop"
$arrel = Split-Path -Parent $PSScriptRoot
$pyw = (Get-Command pyw.exe -ErrorAction SilentlyContinue).Source
if (-not $pyw) { throw "No s'ha trobat pyw.exe: instal·la Python 3.12 amb el llançador «py»." }
$iniciador = Join-Path $PSScriptRoot "r1_MuscleDecode.pyw"
$escriptori = [Environment]::GetFolderPath("Desktop")
$shell = New-Object -ComObject WScript.Shell
foreach ($d in @(@{Nom = "MuscleDecode"; Args = ""}, @{Nom = "MuscleDecode (demo)"; Args = " --demo"})) {
    $lnk = $shell.CreateShortcut((Join-Path $escriptori ($d.Nom + ".lnk")))
    $lnk.TargetPath = $pyw
    $lnk.Arguments = '"' + $iniciador + '"' + $d.Args
    $lnk.WorkingDirectory = $arrel
    $lnk.IconLocation = "$pyw,0"
    $lnk.Description = "MuscleDecode: carpeta DICOM d'un pacient -> anàlisi -> revisió -> informe PDF"
    $lnk.Save()
    Write-Host "Drecera creada: $($d.Nom)"
}
