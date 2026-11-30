param([string]$PyInstallerModules, [string]$ImageModules, [string]$OutputDirectory, [string]$ElectronDirectory,
      [string]$McpModules)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

function Invoke-Freeze($Entry, $Options, $DependencyDirectories) {
    $directories = @($PyInstallerModules; $ImageModules; $DependencyDirectories) |
        Where-Object { $_ } | ForEach-Object { (Resolve-Path -LiteralPath $_).Path } | Select-Object -Unique
    $sites = ConvertTo-Json -InputObject @($directories | Where-Object { $_ }) -Compress
    python -c 'import json, site, sys; [site.addsitedir(p) for p in json.loads(sys.argv[1])]; from PyInstaller.__main__ import run; run(sys.argv[2:])' `
        $sites @Options $Entry
    if ($LASTEXITCODE) { throw "Unable to build $Entry." }
}

function Build-Worker($Destination, $Build) {
    $options = @('--noconfirm', '--onefile', '--console', '--name', 'LuvPetToolWorker',
                 '--distpath', $Destination, '--workpath', $Build, '--specpath', $Build)
    Invoke-Freeze workshop_editor.py $options $McpModules
    if (!(Test-Path -LiteralPath (Join-Path $Destination 'LuvPetToolWorker.exe'))) {
        throw 'Unable to build the LuvPetTool worker.'
    }
}

Push-Location $PSScriptRoot
try {
    if ($ElectronDirectory) {
        $runtime = (Resolve-Path -LiteralPath $ElectronDirectory).Path
        $binary = Get-ChildItem -LiteralPath $runtime -Filter '*.exe' -File |
            Where-Object Name -in 'electron.exe', 'BandoriLovePet.exe' | Select-Object -First 1
        if (!$binary) { throw 'Electron executable was not found.' }
        $target = if ($OutputDirectory) { [IO.Path]::GetFullPath($OutputDirectory) }
                  else { Join-Path $PSScriptRoot 'dist/LuvPetTool-Electron' }
        if (Test-Path -LiteralPath $target) { throw 'Use a fresh Electron output directory.' }
        $resources = Join-Path $target 'resources'
        $desktop = Join-Path $resources 'app'
        $backend = Join-Path $resources 'backend'
        New-Item -ItemType Directory -Path $target,$desktop,$backend -Force | Out-Null
        Get-ChildItem -LiteralPath $runtime | Where-Object { $_.Name -notin @('resources', $binary.Name) } |
            Copy-Item -Destination $target -Recurse
        Copy-Item -LiteralPath $binary.FullName -Destination (Join-Path $target 'LuvPetTool.exe')
        Copy-Item -LiteralPath 'package.json','desktop','ui' -Destination $desktop -Recurse
        Build-Worker $backend (Join-Path $PSScriptRoot 'build/electron-worker')
        Get-Item -LiteralPath (Join-Path $target 'LuvPetTool.exe')
        return
    }
    $target = if ($OutputDirectory) { [IO.Path]::GetFullPath($OutputDirectory) }
              else { Join-Path $PSScriptRoot 'dist' }
    $build = Join-Path $PSScriptRoot 'build/legacy'
    $options = @('--onefile', '--windowed', '--name', 'LuvPetTool', '--distpath', $target,
                 '--workpath', $build, '--specpath', $build)
    Invoke-Freeze role_builder.py $options
    Build-Worker $target (Join-Path $build 'mcp')
} finally {
    Pop-Location
}
