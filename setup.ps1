# Installs what Video Generater needs. Safe to run again: finished parts are skipped.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-Location $PSScriptRoot

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}

function Install-Program($name, $id, $found) {
    if ($found) { Write-Host "$name is already installed."; return }
    Write-Host "Installing $name ..."
    winget install --id $id --exact --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw "$name could not be installed. Install it by hand, then run setup.bat again." }
    Refresh-Path
}

function Get-Voice($folder, $name, $url, $smallest) {
    $target = Join-Path $PSScriptRoot "data\voices\$folder\$name"
    if ((Test-Path $target) -and (Get-Item $target).Length -ge $smallest) { Write-Host "$name is already here."; return }
    New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
    Write-Host "Downloading $name ..."
    & curl.exe -L --fail --retry 5 --retry-delay 5 -o "$target.part" $url
    if ($LASTEXITCODE -ne 0) { throw "$name could not be downloaded. Check the internet connection, then run setup.bat again." }
    if ((Get-Item "$target.part").Length -lt $smallest) { throw "$name is not complete. Run setup.bat again." }
    Move-Item -Force "$target.part" $target
}

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'winget is missing. Install "App Installer" from the Microsoft Store, then run setup.bat again.' }

Install-Program 'uv' 'astral-sh.uv' (Get-Command uv -ErrorAction SilentlyContinue)
Install-Program 'Git' 'Git.Git' (Get-Command git -ErrorAction SilentlyContinue)
Install-Program 'FFmpeg' 'Gyan.FFmpeg' (Get-Command ffmpeg -ErrorAction SilentlyContinue)
$blender = (Get-Command blender -ErrorAction SilentlyContinue) -or (Test-Path "$env:ProgramFiles\Blender Foundation\Blender *\blender.exe")
Install-Program 'Blender' 'BlenderFoundation.Blender' $blender

& (Join-Path $PSScriptRoot 'update.ps1')

Write-Host 'Installing the video software ...'
foreach ($part in '.', 'tools\voice_kokoro', 'tools\voice_piper') {
    uv sync --no-dev --python 3.12 --project $part
    if ($LASTEXITCODE -ne 0) { throw "The packages for '$part' could not be installed." }
}

$kokoro = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0'
Get-Voice 'kokoro' 'kokoro-v1.0.onnx' "$kokoro/kokoro-v1.0.onnx" 300000000
Get-Voice 'kokoro' 'voices-v1.0.bin' "$kokoro/voices-v1.0.bin" 20000000
$piper = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/kn/kn_IN/google/medium'
Get-Voice 'piper' 'kn_IN-google-medium.onnx' "$piper/kn_IN-google-medium.onnx" 60000000
Get-Voice 'piper' 'kn_IN-google-medium.onnx.json' "$piper/kn_IN-google-medium.onnx.json" 3000

Write-Host ''
Write-Host 'Everything is ready. Double-click start.bat to open the app.' -ForegroundColor Green
