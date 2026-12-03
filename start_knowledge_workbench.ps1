param(
    [string]$OutputDirectory,
    [Nullable[int]]$Port,
    [switch]$Check,
    [switch]$Help
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pythonExecutable = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonExecutable -PathType Leaf)) {
    throw 'Project .venv is missing. Create it and install requirements first.'
}
. (Join-Path $PSScriptRoot '.venv/Scripts/Activate.ps1')
$launcherArguments = @('-m', 'backend.app.knowledge_base.serve_knowledge_base')
if ($PSBoundParameters.ContainsKey('OutputDirectory')) {
    if ([string]::IsNullOrWhiteSpace($OutputDirectory)) { throw 'OutputDirectory must not be empty.' }
    $launcherArguments += @('--output-dir', $OutputDirectory)
}
if ($PSBoundParameters.ContainsKey('Port')) { $launcherArguments += @('--port', [string]$Port) }
if ($Check) { $launcherArguments += '--check' }
if ($Help) { $launcherArguments += '--help' }
& $pythonExecutable @launcherArguments
exit $LASTEXITCODE
