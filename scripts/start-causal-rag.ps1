# Start the loopback API and a local copy of the website. No public listener.
[CmdletBinding()]
param(
    [switch]$Update,
    [switch]$BuildSite
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$cache = Join-Path $root '.cache\causal-rag'
$site = Join-Path $cache 'site'
$url = 'http://127.0.0.1:8765'
if (-not (Test-Path -LiteralPath $python)) { throw 'Set up .venv first. See ops/causal-rag.md.' }
Push-Location $root
try {
    New-Item -ItemType Directory -Path $cache -Force | Out-Null
    if ($Update -or -not (Test-Path -LiteralPath "$cache\library.sqlite3") -or
        -not (Test-Path -LiteralPath "$cache\minilm\model_quint8_avx2.onnx")) {
        & $python -m research_news.causal_rag index
        if ($LASTEXITCODE -ne 0) { throw 'Indexing failed.' }
    }
    if ($BuildSite -or -not (Test-Path -LiteralPath "$site\causal-qa\index.html")) {
        & $python -m mkdocs build --strict --site-dir $site
        if ($LASTEXITCODE -ne 0) { throw 'Site build failed.' }
    }
    $info = $null
    try { $info = Invoke-RestMethod "$url/api/causal/status" -TimeoutSec 3 } catch {}
    if (-not $info.model) {
        $process = Start-Process -FilePath $python -ArgumentList '-m','research_news.causal_rag','serve' -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardError "$cache\server.log" -RedirectStandardOutput "$cache\output.log"
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            if ($process.HasExited) { break }
            try { $info = Invoke-RestMethod "$url/api/causal/status" -TimeoutSec 2 } catch {}
            if ($info.model) { break }
        }
        if (-not $info.model) { throw "Could not start the PDF assistant. Check $cache\server.log" }
        Write-Host "Service PID $($process.Id)"
    }
    Write-Host "$($info.documents) documents, $($info.pages) pages, $($info.model)"
    Write-Host "$url/causal-qa/"
} finally {
    Pop-Location
}
