# Our own voice model, step by step, on the PC with the big graphics card. Every step can be run again and continues.
#   run.ps1 prepare                         packages and models (about 8 GB of downloads)
#   run.ps1 clone -Source sample.ogg        a first clone from a short sample
#   run.ps1 listen                          hear the clone in English, Hindi and Kannada
#   run.ps1 data -Source folder             training data from the recordings of lines\*.txt
#   run.ps1 videos -Source folder -Sample sample.ogg [-Cpu] [-Codes] [-Match 0.8] [-Quiet 20]     your speech from your own videos
#   run.ps1 words                           writes down what you say in those pieces, before videos -Codes
#   run.ps1 train                           a short test, then the training
#   run.ps1 compare -Run v1,v2              measures these runs on lines they never saw
#   run.ps1 listen -Run v1/step_00150       blind test of this version against the untrained one
#   run.ps1 choose -Run v1/step_00150       use this version in the videos
#   run.ps1 voices -Source appfolder        two women and two men, from the Kokoro voices of the app
#   run.ps1 tryout -Run v1/step_00150       a short lesson told by these four voices
#   run.ps1 talking -Source folder          measures pauses, speed and melody in the videos
#   run.ps1 many                            gets natural talk of many people (23 GB) and shows what was chosen; many.py make then prepares it
param(
    [Parameter(Mandatory)][ValidateSet('prepare', 'clone', 'data', 'videos', 'words', 'train', 'compare', 'listen', 'choose', 'voices', 'tryout', 'talking', 'many')][string]$Step,
    [string]$Source, [string]$Name = 'teacher', [string]$Run, [string]$Sample, [switch]$Cpu, [switch]$Codes, [double]$Match, [double]$Quiet, [string[]]$Also
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if ($Source) { $Source = (Resolve-Path $Source).Path }
if ($Sample) { $Sample = (Resolve-Path $Sample).Path }
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = '1'
$env:USE_HUB_KERNELS = 'NO'  # no program code from Hugging Face that nobody asked for
$models = [IO.Path]::GetFullPath("$PSScriptRoot\..\..\data\voices\teacher")
$env:TORCH_HOME = "$models\torch"  # MioCodec downloads one more model by itself
$py = "$PSScriptRoot\.venv\Scripts\python.exe"

function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE) { Write-Host "Stopped: $Program $Arguments. Run the same step again to continue."; exit 1 }
}
function Get-Model([string]$Repo, [string]$Folder, [string[]]$Files = @()) {
    Invoke-Checked "$PSScriptRoot\.venv\Scripts\hf.exe" (@('download', $Repo) + $Files + @('--local-dir', "$models\$Folder"))
}

switch ($Step) {
    'prepare' {
        Invoke-Checked 'uv' @('sync')
        Invoke-Checked $py @('-c', "import torch, torchaudio, miocodec; assert torch.cuda.is_available(), 'PyTorch cannot see the graphics card'; print(torch.__version__, torchaudio.__version__, torch.cuda.get_device_name(0))")
        Get-Model 'SPRINGLab/Indic-Mio' 'indic-mio'
        Get-Model 'Aratako/MioCodec-25Hz-24kHz' 'codec' @('config.yaml', 'model.safetensors')
        Get-Model 'SajayR/omniasr-ctc-300m-forced-aligner' 'aligner'
        Get-Model 'microsoft/wavlm-base-plus-sv' 'ear'
        Write-Host 'Ready for: run.ps1 clone -Source sample.ogg'
    }
    'clone' { Invoke-Checked $py @('recordings.py', 'clone', $Source, '--name', $Name) }
    'data' { Invoke-Checked $py @('recordings.py', 'data', $Source, '--name', $Name) }
    'videos' {
        $list = @('videos.py', $Source, '--sample', $Sample, '--name', $Name)
        if ($Match) { $list += @('--match', "$Match") }
        if ($Quiet) { $list += @('--quiet', "$Quiet") }
        if ($Cpu) { $list += '--cpu' }
        if ($Codes) { $list += '--codes' }
        Invoke-Checked $py $list
    }
    'words' {
        # This model asks each person to accept its terms on its page first, and then to sign in once with hf.exe auth login.
        if (-not (Test-Path "$models\writer\model.safetensors")) {   # only its own files: nemo holds a second copy of the model
            Get-Model 'bodhan-ai/indic-transcribe-core' 'writer' @('config.json', 'generation_config.json', 'model.safetensors', 'feature_extractor.safetensors', 'tokenizer_config.json', 'tokenizer_multilingual.model', 'tokenizer_spl_tokens.model', 'configuration_indic_canary.py', 'feature_extraction_indic_canary.py', 'indic_transcribe.py', 'lid.py', 'long_form.py', 'modeling_indic_canary.py', 'tokenization_indic_canary.py', 'README.md', 'Bodhan_AI_Open_Model_License.md')
        }
        Invoke-Checked $py (@('words.py', '--name', $Name) + $(if ($Source) { @('--file', $Source) } else { @() }) + $(if ($Also) { @('--also') + $Also.Split(',') } else { @() }))
    }
    'train' {
        if (-not $Run) { $Run = 'v1' }
        if (-not (Test-Path "$models\voices\$Name\runs\$Run")) {
            Invoke-Checked $py @('train.py', '--name', $Name, '--run', "test_$(Get-Date -Format HHmmss)", '--max-steps', '10', '--save-every', '10')
        }
        Invoke-Checked $py @('train.py', '--name', $Name, '--run', $Run)
    }
    'compare' { Invoke-Checked $py (@('compare.py', '--name', $Name, '--runs') + $Run.Split(',')) }
    'listen' { Invoke-Checked $py (@('listen.py', '--name', $Name) + $(if ($Run) { @('--run', $Run) } else { @() })) }
    'voices' { Invoke-Checked $py @('voices.py', '--app', $Source) }
    'tryout' { Invoke-Checked $py (@('tryout.py') + $(if ($Run) { @('--adapter', "$Name/runs/$Run") } else { @() })) }
    'talking' { Invoke-Checked $py @('talking.py', '--folder', $Source, '--name', $Name) }
    'many' { Invoke-Checked $py @('many.py', 'get'); Invoke-Checked $py @('many.py', 'plan') }
    'choose' { Invoke-Checked $py @('listen.py', '--name', $Name, '--choose', $Run) }
}
