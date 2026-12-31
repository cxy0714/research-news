# Manage the public Q&A trial from a foreground terminal. No startup tasks.
[CmdletBinding()]
param(
    [ValidateSet('Status', 'Api', 'Tunnel')]
    [string]$Action = 'Status'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$cache = Join-Path $root '.cache\causal-rag'
$local = 'http://127.0.0.1:8766'
$headers = @{ Origin = 'https://cxy0714.github.io' }

function Get-CausalTrialStatus([string]$Base) {
    $info = Invoke-RestMethod -Uri "$Base/api/causal/status" -TimeoutSec 12 -Headers $headers -MaximumRedirection 0
    if ($info.mode -ne 'public' -or $null -eq $info.quota -or
        $info.quota.daily_limit -lt 1 -or $info.quota.daily_limit -gt 200) {
        throw 'Expected the public Q&A API with at most 200 questions per day.'
    }
    return $info
}

Push-Location $root
try {
    if ($Action -eq 'Api') {
        if (Get-NetTCPConnection -LocalPort 8766 -State Listen -ErrorAction SilentlyContinue) {
            throw 'Port 8766 is in use. Run the Status check first.'
        }
        & "$root\.venv\Scripts\python.exe" -m research_news.causal_rag serve-public
        return
    }

    $info = Get-CausalTrialStatus $local
    Write-Host "Local public API ready. $($info.documents) PDFs, $($info.quota.remaining)/$($info.quota.daily_limit) questions remaining."
    $origin = (Get-Content -LiteralPath "$root\docs\data\causal-endpoint.json" -Raw | ConvertFrom-Json).origin
    if ($origin -cnotmatch '^https://[a-z0-9-]+\.trycloudflare\.com$') {
        throw 'No verified Cloudflare trial URL configured.'
    }
    if ($Action -eq 'Status') {
        $remote = Get-CausalTrialStatus $origin
        if ($remote.documents -ne $info.documents -or $remote.model -ne $info.model -or
            $remote.quota.daily_limit -ne $info.quota.daily_limit) {
            throw 'Remote trial settings do not match the local API.'
        }
        Write-Host "Public endpoint ready. $($remote.model) via $origin"
        return
    }

    # Reconnect only the dedicated public service. No arbitrary port or host.
    $listener = Get-NetTCPConnection -State Listen -LocalPort 8766
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    if ($listener.LocalAddress -ne '127.0.0.1' -or
        $owner.CommandLine -notmatch ' -m research_news\.causal_rag serve-public\s*$') {
        throw 'Refusing to share an unrecognized process.'
    }
    if (Get-NetTCPConnection -LocalPort 20241 -State Listen -ErrorAction SilentlyContinue) {
        throw 'The connector port is already in use. Run the Status check first.'
    }
    $client = Join-Path $cache 'cloudflared.exe'
    $signature = Get-AuthenticodeSignature -LiteralPath $client
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Cloudflare, Inc\.') {
        throw 'Install the signed Cloudflare client in the local cache.'
    }
    $credentials = Join-Path $cache 'quick-tunnel.json'
    $id = [guid](Get-Content -LiteralPath $credentials -Raw | ConvertFrom-Json).TunnelID
    & $client tunnel --no-autoupdate --protocol http2 --metrics 127.0.0.1:20241 --credentials-file $credentials --url $local run $id
} finally {
    Pop-Location
}
