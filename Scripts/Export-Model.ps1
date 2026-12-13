<#
.SYNOPSIS
Export a .blend to Web/public/models/<Id>.glb if it fits the model budget.
.EXAMPLE
.\Scripts\Export-Model.ps1 -Blend Blender\Buildings\placeholder.blend -Id placeholder
#>
param(
    [Parameter(Mandatory = $true)][string]$Blend,
    [Parameter(Mandatory = $true)][ValidatePattern('^[a-z0-9-]+$')][string]$Id,
    [ValidateSet('building', 'stand')][string]$Kind,
    [string]$Blender = $env:BLENDER_EXE
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$scripts = Join-Path $root 'Blender\Scripts'

if (-not $Kind) {
    if ($Id -eq 'stand') { $Kind = 'stand' } else { $Kind = 'building' }
}

if (-not $Blender) {
    $Blender = Get-ChildItem (Join-Path $env:ProgramFiles 'Blender Foundation\Blender *\blender.exe') -ErrorAction SilentlyContinue |
        Sort-Object { [version]($_.Directory.Name -replace '[^0-9.]', '') } |
        Select-Object -Last 1 -ExpandProperty FullName
}
if (-not $Blender -or -not (Test-Path -LiteralPath $Blender)) {
    throw 'blender.exe not found. Pass -Blender <path> or set BLENDER_EXE.'
}
$blendPath = (Resolve-Path -LiteralPath $Blend).Path

# Export to a temporary file first: an over-budget model must not reach Web/public.
$temp = Join-Path ([IO.Path]::GetTempPath()) ('liblib-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temp | Out-Null
try {
    $glb = Join-Path $temp "$Id.glb"
    $common = @('-b', $blendPath, '--factory-startup', '--python-exit-code', '1', '-P')

    $log = & $Blender @common (Join-Path $scripts 'export_glb.py') -- --collection Export --out $glb
    if ($LASTEXITCODE -ne 0) {
        $log | Write-Host
        Write-Host "FAILED ${Id}: export error, nothing written."
        exit 1
    }

    $log = & $Blender @common (Join-Path $scripts 'check_budget.py') -- --kind $Kind --glb $glb
    $code = $LASTEXITCODE
    $report = @($log | Where-Object { $_ -match '^(BUDGET|ERROR)' })
    if ($report.Count -gt 0) { $report | Write-Host } else { $log | Write-Host }
    if ($code -ne 0) {
        Write-Host "FAILED ${Id}: budget check, nothing written."
        exit 1
    }

    $models = Join-Path $root 'Web\public\models'
    New-Item -ItemType Directory -Force -Path $models | Out-Null
    Copy-Item -LiteralPath $glb -Destination (Join-Path $models "$Id.glb") -Force
    Write-Host "OK ${Id}: Web/public/models/$Id.glb"
}
finally {
    Remove-Item -LiteralPath $temp -Recurse -Force
}
