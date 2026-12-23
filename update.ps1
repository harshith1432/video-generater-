# Brings this folder to the newest version on GitHub. Used by setup.bat and start.bat.
# It never stops the app from opening: without internet, the version already here is used.
# Videos, voices, trained models and other files in "data" are not touched.
param([string]$Source = 'https://github.com/harshith1432/video-generater-.git')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'never'

function Invoke-Git {
    & git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=20 @args
    if ($LASTEXITCODE -ne 0) { throw "git $($args[0]) did not work" }
}

function Get-Newest {
    Invoke-Git fetch -q origin
    Invoke-Git remote set-head origin -a | Out-Null
    & git cat-file -e origin/HEAD:pyproject.toml
    return $LASTEXITCODE -eq 0
}

function Update-Packages {
    Write-Host 'Updating the packages ...'
    foreach ($part in '.', 'tools/voice_kokoro', 'tools/voice_piper') {
        & uv sync -q --no-dev --python 3.12 --project $part
        if ($LASTEXITCODE -ne 0) { throw "the packages for '$part' could not be updated" }
    }
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host 'Updates are off because Git is not installed. Run setup.bat to turn them on.'
    exit 0
}

try {
    if (-not (Test-Path '.git')) {
        # This folder was copied here by hand. Connect it to GitHub.
        Invoke-Git init -q
        Invoke-Git remote add origin $Source
    }
    if (-not (Get-Newest)) {
        Write-Host 'The software is not on GitHub yet, so there is nothing to update.'
        exit 0
    }
    & git rev-parse -q --verify HEAD | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Invoke-Git reset -q --mixed origin/HEAD
        $changed = @(Invoke-Git -c core.quotepath=off diff --name-only --diff-filter=M)
        if ($changed.Count) {
            $backup = Join-Path 'data/before_update' (Get-Date -Format 'yyyy-MM-dd_HH-mm-ss')
            foreach ($file in $changed) {
                $target = Join-Path $backup $file
                New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
                Copy-Item -LiteralPath $file $target
            }
            Write-Host "Files that were different are kept in $backup"
        }
        Invoke-Git checkout -q -f -- .
    }
    else {
        Invoke-Git merge -q --ff-only origin/HEAD
    }
    # Remember which version the packages belong to, so an interrupted update is finished next time.
    $stamp = 'data/packages_version.txt'
    $now = & git rev-parse HEAD
    if (-not (Test-Path $stamp) -or (Get-Content $stamp) -ne $now) {
        Update-Packages
        New-Item -ItemType Directory -Force 'data' | Out-Null
        Set-Content $stamp $now
    }
    Write-Host "Up to date: version $(& git log -1 '--format=%cd %h' '--date=format:%Y-%m-%d %H:%M')" -ForegroundColor Green
}
catch {
    Write-Host "Could not update: $($_.Exception.Message). Opening the version that is already here." -ForegroundColor Yellow
    Write-Host 'This happens without internet, or when a file changed on this PC was also changed on GitHub.'
}
exit 0
