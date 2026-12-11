$root = git rev-parse --show-toplevel 2>$null
if (-not $root) {
    Write-Host "not a git work tree"
    exit 1
}

git -C $root config core.hooksPath .githooks
if ($LASTEXITCODE -ne 0) {
    Write-Host "git config core.hooksPath failed"
    exit 1
}

$now = git -C $root config --get core.hooksPath
if ($now -ne '.githooks') {
    Write-Host "hooksPath not applied, got: $now"
    exit 1
}

foreach ($h in @('pre-commit', 'pre-push')) {
    $p = Join-Path $root ".githooks\$h"
    if (-not (Test-Path -LiteralPath $p)) {
        Write-Host "missing hook file: $p"
        exit 1
    }
}

Write-Host "core.hooksPath = $now"
Write-Host "hooks ready: pre-commit, pre-push"
exit 0
