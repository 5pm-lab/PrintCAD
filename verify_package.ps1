param([Parameter(Mandatory=$true)][string]$FreeCADPython)
$ErrorActionPreference='Stop'
$FreeCADPython=(Resolve-Path -LiteralPath $FreeCADPython).Path
$before=$env:FREECAD_USER_HOME
Push-Location $PSScriptRoot
function Invoke-PrintCADCheck {
    param([string]$Script,[string[]]$Parameters=@())
    & $FreeCADPython -B -u $Script @Parameters
    if ($LASTEXITCODE -ne 0) { throw "$Script failed ($LASTEXITCODE)" }
}
try {
    $zip='PrintCAD-v0.9.2-MIT.zip'
    $expected=(Get-Content -Raw 'PrintCAD-v0.9.2-MIT.sha256').Split(' ')[0]
    if ((Get-FileHash -LiteralPath $zip).Hash -ne $expected) { throw 'ZIP hash mismatch' }
    $run=[guid]::NewGuid().ToString('N')
    $env:FREECAD_USER_HOME=Join-Path $env:TEMP "PrintCAD-092-dist-$run"
    $folder=Join-Path $env:FREECAD_USER_HOME 'package'
    Expand-Archive -LiteralPath $zip -DestinationPath $folder
    $sample=Join-Path $env:FREECAD_USER_HOME 'test.FCStd'
    Invoke-PrintCADCheck -Script 'check_distribution.py' -Parameters @($folder)
    Invoke-PrintCADCheck -Script 'check_release.py'
    Invoke-PrintCADCheck -Script 'smoke.py' -Parameters @('--installed','--save',$sample)
    Invoke-PrintCADCheck -Script 'check_ai.py'
    Invoke-PrintCADCheck -Script 'check_v09.py'
    Invoke-PrintCADCheck -Script 'check_ui.py'
    $env:FREECAD_USER_HOME=Join-Path $env:TEMP "PrintCAD-092-native-$run"
    New-Item -ItemType Directory -Path $env:FREECAD_USER_HOME | Out-Null
    Invoke-PrintCADCheck -Script 'verify_native.py' -Parameters @($sample)
    Write-Output "PASS. Test copy: $sample"
} finally {
    $env:FREECAD_USER_HOME=$before
    Pop-Location
}
