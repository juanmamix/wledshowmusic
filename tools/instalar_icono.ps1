# Crea el acceso directo "Show de luces" en el escritorio.
#   powershell -ExecutionPolicy Bypass -File tools\instalar_icono.ps1
$raiz = Split-Path -Parent $PSScriptRoot
$python = Join-Path (Split-Path -Parent $raiz) '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $python)) { Write-Error "No encuentro Python en $python"; exit 1 }
$destino = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Show de luces.lnk'
$acceso = (New-Object -ComObject WScript.Shell).CreateShortcut($destino)
$acceso.TargetPath = $python
$acceso.Arguments = '-m showled --escritorio'
$acceso.WorkingDirectory = $raiz
$acceso.IconLocation = (Join-Path $raiz 'static\icono.ico')
$acceso.Description = 'Show de luces para las tiras WLED'
$acceso.Save()
Write-Output "Listo: $destino"
