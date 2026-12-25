<#
Regenerates each release module's documentation with the Module Editor, headless.

Checklist DOC-01: "module documentation regenerated from the editor after the
module fixes". Loads the built editor assembly and calls what the Generate
Documentation button calls (HTMLGenerator.GenerateDocumentation, then
DeviceGenerator.GenerateDevicesPage), without the dialogs.

The pages stay where the editor writes them, modules/<MODULE>/documentation/,
and are published with the module (owner, 2026-11-24; MOD-18 accepts exactly
them). The folder there is first moved to
<BackupRoot>/<MODULE>/documentation.bak-<yyyyMMdd_HHmmss>/, so nothing of an
older run stays (a renamed Digimon's picture); it is moved back when the
module fails to generate.

    powershell -NoProfile -ExecutionPolicy Bypass -File tests/release/editor_docs.ps1                    # every module of the release
    powershell -NoProfile -ExecutionPolicy Bypass -File tests/release/editor_docs.ps1 -Modules DMC,IC   # these

Without -Modules: module_audit.NEXT_RELEASE_MODULES. -Exe, -ModulesRoot and
-BackupRoot (default utilities/backups/modules) point it elsewhere.

Exit 1 when any module fails to generate.
#>
param(
    [string[]]$Modules = @(),
    [string]$Exe = "E:\Omnipet Module Editor\OmnipetModuleEditor\bin\Release\OmnipetModuleEditor.exe",
    [string]$ModulesRoot = "",
    [string]$BackupRoot = ""
)
$ErrorActionPreference = "Stop"
if (-not $Modules) {
    # The release's modules, from their one list (module_audit.NEXT_RELEASE_MODULES)
    $Modules = @(& python -B -c "import sys; sys.path.insert(0, r'$PSScriptRoot'); import module_audit; print(','.join(module_audit.NEXT_RELEASE_MODULES))")
    if ($LASTEXITCODE -ne 0 -or -not $Modules) { Write-Error "Could not read module_audit.NEXT_RELEASE_MODULES" }
}
# -File passes "DMC,IC" as one string
$Modules = @($Modules | ForEach-Object { $_ -split "," } | Where-Object { $_ })
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if (-not $ModulesRoot) { $ModulesRoot = Join-Path $root "modules" }
if (-not $BackupRoot) { $BackupRoot = Join-Path $root "utilities\backups\modules" }
if (-not (Test-Path $Exe)) { Write-Error "Editor build not found: $Exe (build it with MSBuild first)" }

# The .exe.config binding redirects do not apply inside PowerShell: resolve
# every dependency from the editor's own bin folder, whatever version is asked.
$bin = Split-Path $Exe
$handler = [System.ResolveEventHandler]{
    param($s, $e)
    $name = (New-Object System.Reflection.AssemblyName($e.Name)).Name
    $path = Join-Path $bin "$name.dll"
    if (Test-Path $path) { return [System.Reflection.Assembly]::LoadFrom($path) }
    return $null
}
[System.AppDomain]::CurrentDomain.add_AssemblyResolve($handler)
$asm = [System.Reflection.Assembly]::LoadFrom($Exe)

$static = [System.Reflection.BindingFlags]"Public, NonPublic, Static"
$htmlType = $asm.GetType("OmnipetModuleEditor.controls.HTMLGenerator")
$deviceType = $asm.GetType("OmnipetModuleEditor.docgenerators.DeviceGenerator")
if ($htmlType -eq $null -or $deviceType -eq $null) { Write-Error "Generators not found in the editor build" }
$generate = $htmlType.GetMethod("GenerateDocumentation", $static, $null, [type[]]@([string]), $null)
$devices = $deviceType.GetMethod("GenerateDevicesPage", $static, $null, [type[]]@([string], [string]), $null)

# The generators read and write relative to the working directory in places.
$failed = 0
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
foreach ($m in $Modules) {
    $dir = Join-Path $ModulesRoot $m
    $docDir = Join-Path $dir "documentation"
    if (-not (Test-Path (Join-Path $dir "module.json"))) { "{0,-7} no module.json" -f $m; $failed++; continue }
    $dest = $null
    if (Test-Path $docDir) {
        $dest = Join-Path $BackupRoot "$m\documentation.bak-$stamp"
        if (Test-Path $dest) { "{0,-7} backup {1} exists" -f $m, $dest; $failed++; continue }
        New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
        Move-Item -LiteralPath $docDir -Destination $dest
    }
    $prev = [Environment]::CurrentDirectory
    try {
        [Environment]::CurrentDirectory = $dir
        [void]$generate.Invoke($null, @([string]$dir))
        [void]$devices.Invoke($null, @([string]$docDir, [string]$dir))
        # A module.json the editor cannot read gives pages of an "Unknown Module"
        if ([IO.File]::ReadAllText((Join-Path $docDir "index.html")).Contains("Unknown Module")) { throw "module.json could not be read" }
        $pages = @(Get-ChildItem -File $docDir -Filter *.html).Count
        $pictures = @(Get-ChildItem -File (Join-Path $docDir "assets") -Filter *.png).Count
        "{0,-7} ok, {1} pages, {2} pictures" -f $m, $pages, $pictures
    } catch {
        "{0,-7} FAILED: {1}" -f $m, $_.Exception.GetBaseException().Message
        $failed++
        if ($dest) {
            [Environment]::CurrentDirectory = $prev
            if (Test-Path $docDir) { Remove-Item -Recurse -Force -LiteralPath $docDir }
            Move-Item -LiteralPath $dest -Destination $docDir
            "{0,-7} the documentation it had is back" -f $m
        }
    } finally {
        [Environment]::CurrentDirectory = $prev
    }
}
if ($failed) { exit 1 }
