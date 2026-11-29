# GubiAI Open - one-time setup (Windows, PowerShell 5.1+).
# Creates the Python environment and downloads llama.cpp, the language model and the voices.
#   powershell -ExecutionPolicy Bypass -File setup.ps1            # everything
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -BaseModel # upstream Qwen3-4B instead of the fine-tune
#   other switches: -EmbeddedPython (ignore installed Python), -SkipPython, -SkipModel, -SkipVoices
param(
    [switch]$BaseModel,
    [switch]$SkipPython,
    [switch]$EmbeddedPython,
    [switch]$SkipModel,
    [switch]$SkipVoices,
    [string]$Release = "v1.0.0"
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$Repo = "anilpaskap01-droid/GubiAI-Open"
$LlamaBuild = "b12843"
$LlamaZip = "llama-$LlamaBuild-bin-win-vulkan-x64.zip"
$LlamaUrl = "https://github.com/ggml-org/llama.cpp/releases/download/$LlamaBuild/$LlamaZip"
$RelBase = "https://github.com/$Repo/releases/download/$Release"
$Assets = Get-Content (Join-Path $Root "assets.json") -Raw | ConvertFrom-Json

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Get-File($url, $dest, $sha) {
    if ((Test-Path $dest) -and $sha) {
        if ((Get-FileHash $dest -Algorithm SHA256).Hash -eq $sha.ToUpper()) { Write-Host "   ok (cached) $dest"; return }
    }
    New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
    Write-Host "   downloading $url"
    $tmp = "$dest.part"
    & curl.exe -L --fail --retry 5 --progress-bar -C - -o $tmp $url
    if ($LASTEXITCODE -ne 0) { throw "download failed: $url" }
    if ($sha) {
        $h = (Get-FileHash $tmp -Algorithm SHA256).Hash
        if ($h -ne $sha.ToUpper()) { Remove-Item $tmp; throw "checksum mismatch for $dest" }
    }
    Move-Item -Force $tmp $dest
}

# 1) Python environment ---------------------------------------------------------------
# Uses an installed Python 3.10+ (a .venv is created); without one, the official embeddable
# Python from python.org is unpacked into runtime\python (nothing is installed system-wide).
$PyEmbedUrl = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
$PyEmbedSha = "4ACBED6DD1C744B0376E3B1CF57CE906F9DC9E95E68824584C8099A63025A3C3"

function Find-Python {
    foreach ($spec in @("py -3.12", "py -3.13", "py -3.11", "py -3.10", "python")) {
        $parts = $spec.Split(" ")
        if (-not (Get-Command $parts[0] -ErrorAction SilentlyContinue)) { continue }
        $rest = @($parts | Select-Object -Skip 1)
        try {
            $v = & $parts[0] @rest -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
            if ($LASTEXITCODE -eq 0 -and $v -match '^\d+\.\d+$' -and [version]$v -ge [version]"3.10") { return $spec }
        } catch {}
    }
    return $null
}

if (-not $SkipPython) {
    Step "Python environment"
    $spec = if ($EmbeddedPython) { $null } else { Find-Python }
    if ($spec) {
        Write-Host "   using $spec"
        $parts = $spec.Split(" ")
        $rest = @($parts | Select-Object -Skip 1)
        if (-not (Test-Path ".venv\Scripts\python.exe")) { & $parts[0] @rest -m venv .venv }
        $pyexe = ".venv\Scripts\python.exe"
    } else {
        Write-Host "   no Python found: using the embeddable Python 3.12 in runtime\python"
        $pyexe = "runtime\python\python.exe"
        if (-not (Test-Path $pyexe)) {
            Get-File $PyEmbedUrl "runtime\python-embed.zip" $PyEmbedSha
            Expand-Archive -Force "runtime\python-embed.zip" "runtime\python"
            Remove-Item "runtime\python-embed.zip"
            # enable site-packages and make the project folder importable (python -m app)
            $pth = Get-ChildItem "runtime\python\python*._pth" | Select-Object -First 1
            $lines = (Get-Content $pth.FullName) -replace '^#\s*import site', 'import site'
            $lines += "..\.."
            Set-Content -Encoding ascii $pth.FullName $lines
            Get-File "https://bootstrap.pypa.io/get-pip.py" "runtime\get-pip.py" $null
            & $pyexe "runtime\get-pip.py" --no-warn-script-location -q
            if ($LASTEXITCODE -ne 0) { throw "pip bootstrap failed" }
            Remove-Item "runtime\get-pip.py"
        }
    }
    & $pyexe -m pip install --disable-pip-version-check --no-warn-script-location -q --upgrade pip
    & $pyexe -m pip install --disable-pip-version-check --no-warn-script-location -q -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
}

# 2) llama.cpp (Vulkan build: NVIDIA, AMD and Intel GPUs, falls back to CPU) ------------
Step "llama.cpp $LlamaBuild"
if (-not (Test-Path "runtime\llama\llama-server.exe")) {
    $zip = "runtime\$LlamaZip"
    Get-File $LlamaUrl $zip $Assets.llama_sha256
    $tmp = "runtime\llama-tmp"
    Expand-Archive -Force $zip $tmp
    New-Item -ItemType Directory -Force "runtime\llama" | Out-Null
    # only what llama-server needs (the other tools' *-impl.dll files are skipped)
    $keep = @("llama-server.exe", "llama-server-impl.dll", "llama.dll", "llama-common.dll", "mtmd.dll", "ggml*.dll", "libomp.dll", "LICENSE*")
    Get-ChildItem $tmp -Recurse -Include $keep | ForEach-Object { Copy-Item $_.FullName "runtime\llama\" -Force }
    Remove-Item -Recurse -Force $tmp, $zip
}

# 3) Language model ------------------------------------------------------------------
if (-not $SkipModel) {
Step "Language model"
if ($BaseModel) {
    $m = $Assets.base_model
} else {
    $m = $Assets.model
}
$url = if ($m.url) { $m.url } else { "$RelBase/$($m.file)" }
Get-File $url "models\llm\$($m.file)" $m.sha256
Set-Content -Encoding ascii "models\llm\active.txt" $m.file

}

# 4) Voices (Turkish Pocket TTS + 23 Piper voices, int8) -------------------------------
if (-not $SkipVoices) {
Step "Voices"
$v = $Assets.voices
if (-not (Test-Path "models\tts\voices-$($v.version).ok")) {
    $zip = "models\$($v.file)"
    Get-File "$RelBase/$($v.file)" $zip $v.sha256
    Expand-Archive -Force $zip "models\tts"
    Remove-Item $zip
    Set-Content "models\tts\voices-$($v.version).ok" "ok"
}

}

Step "Done. Start GubiAI Open with start.bat"
