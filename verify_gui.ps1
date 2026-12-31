param(
    [Parameter(Mandatory=$true)][string]$FreeCADExe,
    [ValidateSet('ux_tools','paint','holes','finish','pie','machining','letter_preview','loft','guides','features263','paint_select','direct','edge_drag','interaction','stage','drafts','upgrade','gesture','edge_pick','polish','workflow')]
    [string[]]$Checks=@('ux_tools','paint')
)
$ErrorActionPreference='Stop'
$exe=(Resolve-Path -LiteralPath $FreeCADExe).Path
foreach ($check in $Checks) {
    $folder=Join-Path $env:TEMP ("PrintCAD-gui-"+[guid]::NewGuid())
    $mod=New-Item -ItemType Directory -Path (Join-Path $folder 'Mod')
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'PrintCAD') -Destination $mod.FullName -Recurse
    $start=[System.Diagnostics.ProcessStartInfo]::new()
    $start.FileName=$exe
    $start.UseShellExecute=$false
    $start.WindowStyle='Hidden'
    $start.WorkingDirectory=$PSScriptRoot
    $start.Arguments='"'+(Join-Path $PSScriptRoot 'verify_gui.FCMacro')+'"'
    $start.EnvironmentVariables['FREECAD_USER_HOME']=$folder
    $start.EnvironmentVariables['PRINTCAD_GUI_CHECK']=Join-Path $PSScriptRoot "check_$check.py"
    $log=Join-Path $folder 'check.log'
    Write-Output "Running $check ($log)"
    $proc=[System.Diagnostics.Process]::Start($start)
    if (!$proc.WaitForExit(180000)) { throw "Timeout in $check (PID $($proc.Id))" }
    $lines=Get-Content -LiteralPath $log -Encoding UTF8
    $lines | Select-Object -Last 12
    if ($proc.ExitCode -ne 0 -or $lines -notcontains 'CHECK COMPLETED' -or $lines -match 'Traceback \(most recent call last\)') {
        throw "Failed $check (exit $($proc.ExitCode))"
    }
    Write-Output "$check PASS (exit 0)"
}
