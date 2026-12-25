# Brings this folder to the newest version on GitHub.
# setup.bat and start.bat run it, and Windows runs it every 10 minutes, so all PCs get a change at about the same time.
# It never stops the app from opening: without internet, the version already here is used.
# To stop the 10-minute updates:  powershell -ExecutionPolicy Bypass -File update.ps1 -TurnOff
# Videos, voices, trained models and other files in "data" are not touched.
param(
    [string]$Source = 'https://github.com/harshith1432/video-generater-.git',
    [switch]$Background,
    [switch]$TurnOff
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
# The scheduled run can start with an old Path, from before setup.bat installed uv and Git. Read the current one.
foreach ($scope in 'Machine', 'User') {
    $env:Path += [IO.Path]::PathSeparator + [Environment]::GetEnvironmentVariable('Path', $scope)
}
$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'never'

$choice = 'data/automatic_updates_off.txt'
$taskName = 'Video Generater update ' + ($PSScriptRoot -replace '[\\/:]+', ' ')

function Enable-Schedule {
    if ((Test-Path $choice) -or -not (Get-Command Register-ScheduledTask -ErrorAction SilentlyContinue)) { return }
    if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) { return }
    # conhost --headless runs it without a window popping up.
    $script = Join-Path $PSScriptRoot 'update.ps1'
    $run = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$script`" -Background"
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $run -WorkingDirectory $PSScriptRoot
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 10)
    $limits = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $limits | Out-Null
    Write-Host 'Automatic updates are on: this folder is checked every 10 minutes.'
}

if ($TurnOff) {
    New-Item -ItemType Directory -Force 'data' | Out-Null
    Set-Content $choice 'Delete this file to turn automatic updates on again.'
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host 'Automatic updates are off. The app still updates when you start it.'
    exit 0
}

if ($Background) {
    # Never change the software while a video is being made. An old mark is left from a crash.
    $busy = Get-Item 'data/making_video.txt' -ErrorAction SilentlyContinue
    if ($busy -and $busy.LastWriteTime -gt (Get-Date).AddHours(-6)) { exit 0 }
    # Nobody sees this run, so keep what it says in a file.
    New-Item -ItemType Directory -Force 'data' | Out-Null
    try { Start-Transcript 'data/update_log.txt' -Force | Out-Null } catch { }
}
else {
    try { Enable-Schedule }
    catch { Write-Host "Windows did not allow automatic updates: $($_.Exception.Message)" -ForegroundColor Yellow }
}

function Stop-Run($code) {
    if ($Background) {
        try { Stop-Transcript | Out-Null } catch { }
        exit $code  # Windows shows this as the result of the scheduled task
    }
    exit 0
}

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

function Move-ToNewest {
    # The names in the old versions on GitHub were corrected once, which gave every version a new number.
    # When the version here is on GitHub under another number, go to the newest one. Files changed on this PC stay:
    # like the merge, this stops when a changed file is also different in the newest version.
    & git merge-base --is-ancestor HEAD origin/HEAD
    $older = $LASTEXITCODE -eq 0
    & git merge-base --is-ancestor origin/HEAD HEAD
    $newer = $LASTEXITCODE -eq 0
    if (-not $older -and -not $newer) {
        $files = Invoke-Git rev-parse 'HEAD^{tree}'
        if (@(Invoke-Git log '--format=%T' origin/HEAD) -contains $files) {
            & git update-index -q --refresh | Out-Null  # so that only really changed files count as changed
            Invoke-Git reset -q --keep origin/HEAD
            return
        }
    }
    Invoke-Git merge -q --ff-only origin/HEAD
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
    Stop-Run 0
}

try {
    if (-not (Test-Path '.git')) {
        # This folder was copied here by hand. Connect it to GitHub.
        Invoke-Git init -q
        Invoke-Git remote add origin $Source
    }
    if (-not (Get-Newest)) {
        Write-Host 'The software is not on GitHub yet, so there is nothing to update.'
        Stop-Run 0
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
        Move-ToNewest
    }
    # Install packages only when their lists change, and finish an interrupted installation next time.
    $lists = 'uv.lock', 'tools/voice_kokoro/uv.lock', 'tools/voice_piper/uv.lock'
    $now = ($lists | ForEach-Object { (Get-FileHash $_).Hash }) -join ' '
    $stamp = 'data/packages_installed.txt'
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Write-Host 'The packages are not installed yet. Run setup.bat to finish the setup.' -ForegroundColor Yellow
        $unfinished = $true
    }
    elseif (-not (Test-Path $stamp) -or (Get-Content $stamp) -ne $now) {
        Update-Packages
        New-Item -ItemType Directory -Force 'data' | Out-Null
        Set-Content $stamp $now
    }
    Write-Host "Up to date: version $(& git log -1 '--format=%cd %h' '--date=format:%Y-%m-%d %H:%M')" -ForegroundColor Green
}
catch {
    Write-Host "Could not update: $($_.Exception.Message). Opening the version that is already here." -ForegroundColor Yellow
    Write-Host 'This happens without internet, or when a file changed on this PC was also changed on GitHub.'
    Stop-Run 1
}
if ($unfinished) { Stop-Run 2 }
Stop-Run 0
