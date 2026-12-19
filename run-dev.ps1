$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    if ((Test-Path -LiteralPath (Join-Path $PSScriptRoot '.git') -PathType Leaf) -and (Get-Command git -ErrorAction SilentlyContinue)) {
        $common = git -C $PSScriptRoot rev-parse --path-format=absolute --git-common-dir
        if ($common) {
            $python = Join-Path (Split-Path $common -Parent) '.venv\Scripts\python.exe'
        }
    }
}
if (-not (Test-Path -LiteralPath $python)) {
    $python = 'python'
}
& $python (Join-Path $PSScriptRoot 'run.py') --dev @args
exit $LASTEXITCODE
