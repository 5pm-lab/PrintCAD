param([Parameter(Mandatory=$true)][string]$FreeCADPython,[switch]$CoreOnly,[switch]$CheckUIAndGuides)
$ErrorActionPreference='Stop'
$FreeCADPython=(Resolve-Path -LiteralPath $FreeCADPython).Path
$before=$env:FREECAD_USER_HOME
Push-Location $PSScriptRoot
function Invoke-PrintCADCheck {
    param([string]$Script,[string[]]$Parameters=@())
    if ($Script -notin @('check_distribution.py','verify_native.py')) {
        $env:FREECAD_USER_HOME=Join-Path $env:TEMP ("PrintCAD-test-"+$run+"-"+$Script+"-"+[guid]::NewGuid().ToString("N"))
        $mod=Join-Path $env:FREECAD_USER_HOME 'Mod'
        New-Item -ItemType Directory -Path $mod | Out-Null
        Copy-Item -LiteralPath $installed -Destination $mod -Recurse
    }
    Write-Output "RUN $Script $Parameters"
    if ($Script -eq 'check_distribution.py') {
        & $FreeCADPython -B -u -c "import runpy;runpy.run_path('check_distribution.py')" @Parameters
    } else {
        & $FreeCADPython -B -u $Script @Parameters
    }
    if ($LASTEXITCODE -ne 0) {
        if ($Script -in @('check_distribution.py','smoke.py')) { throw "$Script failed ($LASTEXITCODE)" }
        $failures.Add($Script)
        Write-Warning "$Script failed ($LASTEXITCODE)"
    }
}
try {
    $failures=[System.Collections.Generic.List[string]]::new()
    $zip='PrintCAD-v1.0.0-rc.29-MIT.zip'
    $expected=(Get-Content -Raw 'PrintCAD-v1.0.0-rc.29-MIT.sha256').Split(' ')[0]
    if ((Get-FileHash -LiteralPath $zip).Hash -ne $expected) { throw 'ZIP hash mismatch' }
    $run=[guid]::NewGuid().ToString('N')
    $env:FREECAD_USER_HOME=Join-Path $env:TEMP "PrintCAD-092-dist-$run"
    $folder=Join-Path $env:FREECAD_USER_HOME 'package'
    Expand-Archive -LiteralPath $zip -DestinationPath $folder
    $sample=Join-Path $env:FREECAD_USER_HOME 'test.FCStd'
    Invoke-PrintCADCheck -Script 'check_distribution.py' -Parameters @($folder)
    $installed=Join-Path $env:FREECAD_USER_HOME 'Mod\PrintCAD'
    if ($CheckUIAndGuides) {
        Invoke-PrintCADCheck -Script 'check_ui.py'
        Invoke-PrintCADCheck -Script 'check_guides.py'
        if ($failures.Count) { throw "Failed checks: $failures" }
        Write-Output "UI and guides PASS"
        return
    }
    Invoke-PrintCADCheck -Script 'check_letter_preview.py'
    Invoke-PrintCADCheck -Script 'check_case_storage.py'
    Invoke-PrintCADCheck -Script 'check_stack.py'
    Invoke-PrintCADCheck -Script 'check_stack_ui.py'
    Invoke-PrintCADCheck -Script 'check_drafts.py'
    Invoke-PrintCADCheck -Script 'check_lesson.py'
    Invoke-PrintCADCheck -Script 'check_round_box.py'
    Invoke-PrintCADCheck -Script 'check_release.py'
    Invoke-PrintCADCheck -Script 'smoke.py' -Parameters @('--installed','--bed')
    Invoke-PrintCADCheck -Script 'smoke.py' -Parameters @('--installed','--save',$sample)
    Invoke-PrintCADCheck -Script 'check_v09.py'
    Invoke-PrintCADCheck -Script 'check_ui.py'
    Invoke-PrintCADCheck -Script 'check_edit.py'
    if (-not $CoreOnly) {
    Invoke-PrintCADCheck -Script 'check_axes.py'
    Invoke-PrintCADCheck -Script 'check_pointer.py'
    Invoke-PrintCADCheck -Script 'check_holes.py'
    Invoke-PrintCADCheck -Script 'check_guides.py'
    Invoke-PrintCADCheck -Script 'check_contours.py'
    Invoke-PrintCADCheck -Script 'check_paint_arc.py'
    Invoke-PrintCADCheck -Script 'check_cell_line.py'
    Invoke-PrintCADCheck -Script 'check_paint_trim.py'
    Invoke-PrintCADCheck -Script 'check_paint_profile.py'
    Invoke-PrintCADCheck -Script 'check_paint.py'
    Invoke-PrintCADCheck -Script 'check_clipboard.py'
    Invoke-PrintCADCheck -Script 'check_finish.py'
    Invoke-PrintCADCheck -Script 'check_paint_select.py'
    Invoke-PrintCADCheck -Script 'check_paint_joins.py'
    Invoke-PrintCADCheck -Script 'check_paint_faces.py'
    Invoke-PrintCADCheck -Script 'check_assist.py'
    Invoke-PrintCADCheck -Script 'check_paint_extra.py'
    Invoke-PrintCADCheck -Script 'check_direct.py'
    Invoke-PrintCADCheck -Script 'check_image_studio.py'
    Invoke-PrintCADCheck -Script 'check_placement.py'
    Invoke-PrintCADCheck -Script 'check_slide_drag.py'
    Invoke-PrintCADCheck -Script 'check_machining.py'
    Invoke-PrintCADCheck -Script 'check_shortcuts.py'
    Invoke-PrintCADCheck -Script 'check_board.py'
    Invoke-PrintCADCheck -Script 'check_jig.py'
    Invoke-PrintCADCheck -Script 'check_parts.py'
    Invoke-PrintCADCheck -Script 'check_rotation.py'
    }
    $env:FREECAD_USER_HOME=Join-Path $env:TEMP "PrintCAD-092-native-$run"
    New-Item -ItemType Directory -Path $env:FREECAD_USER_HOME | Out-Null
    Invoke-PrintCADCheck -Script 'verify_native.py' -Parameters @($sample)
    if ($failures.Count) { throw "Failed checks: $failures" }
    Write-Output "PASS. Test copy: $sample"
} finally {
    $env:FREECAD_USER_HOME=$before
    Pop-Location
}
