# GubiAI Open - one-time setup (Windows, PowerShell 5.1+).
# Creates the Python environment and downloads llama.cpp, the language model and the voices.
#   powershell -ExecutionPolicy Bypass -File setup.ps1            # everything
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -BaseModel # upstream Qwen3-4B instead of the fine-tune
param(
    [switch]$BaseModel,
    [switch]$SkipPython,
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
    & curl.exe -L --fail --retry 5 -C - -o $tmp $url
    if ($LASTEXITCODE -ne 0) { throw "download failed: $url" }
    if ($sha) {
        $h = (Get-FileHash $tmp -Algorithm SHA256).Hash
        if ($h -ne $sha.ToUpper()) { Remove-Item $tmp; throw "checksum mismatch for $dest" }
    }
    Move-Item -Force $tmp $dest
}

# 1) Python environment ---------------------------------------------------------------
if (-not $SkipPython) {
    Step "Python environment"
    $py = $null
    foreach ($cand in @(@("py", "-3.12"), @("py", "-3"), @("python"))) {
        try {
            $v = & $cand[0] $cand[1..9] -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
            if ($LASTEXITCODE -eq 0 -and [version]$v -ge [version]"3.10") { $py = $cand; break }
        } catch {}
    }
    if (-not $py) { throw "Python 3.10+ not found. Install it from https://www.python.org/downloads/ and run setup again." }
    if (-not (Test-Path ".venv\Scripts\python.exe")) { & $py[0] $py[1..9] -m venv .venv }
    & .venv\Scripts\python.exe -m pip install --disable-pip-version-check -q --upgrade pip
    & .venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements.txt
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
Step "Language model"
if ($BaseModel) {
    $m = $Assets.base_model
} else {
    $m = $Assets.model
}
$url = if ($m.url) { $m.url } else { "$RelBase/$($m.file)" }
Get-File $url "models\llm\$($m.file)" $m.sha256
Set-Content -Encoding ascii "models\llm\active.txt" $m.file

# 4) Voices (Turkish Pocket TTS + 23 Piper voices, int8) -------------------------------
Step "Voices"
$v = $Assets.voices
if (-not (Test-Path "models\tts\voices-$($v.version).ok")) {
    $zip = "models\$($v.file)"
    Get-File "$RelBase/$($v.file)" $zip $v.sha256
    Expand-Archive -Force $zip "models\tts"
    Remove-Item $zip
    Set-Content "models\tts\voices-$($v.version).ok" "ok"
}

Step "Done. Start GubiAI Open with start.bat"
