<#
.SYNOPSIS
    Create STAGED Okta users from the transform plan (out\okta_users.csv).

.DESCRIPTION
    PowerShell version of the user part of import_okta.py.
    Reads OKTA_ORG_URL and OKTA_API_TOKEN from environment variables. Never paste a token into this file.
    Supports -WhatIf, so you can see every change before making it.
    Existing users (matched on login) are skipped, so re-running is safe.

.EXAMPLE
    $env:OKTA_ORG_URL   = 'https://integrator-1234567.okta.com'
    $env:OKTA_API_TOKEN = Read-Host 'Okta API token' -MaskInput
    .\scripts\powershell\Import-OktaUsers.ps1 -WhatIf
    .\scripts\powershell\Import-OktaUsers.ps1
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$PlanCsv = (Join-Path $PSScriptRoot '..\..\out\okta_users.csv')
)

$ErrorActionPreference = 'Stop'
if (-not $env:OKTA_ORG_URL -or -not $env:OKTA_API_TOKEN) {
    throw 'Set OKTA_ORG_URL and OKTA_API_TOKEN environment variables first.'
}

$base    = $env:OKTA_ORG_URL.TrimEnd('/') + '/api/v1'
$headers = @{ Authorization = "SSWS $($env:OKTA_API_TOKEN)"; Accept = 'application/json' }

$created = 0; $skipped = 0; $failed = 0
foreach ($row in Import-Csv $PlanCsv) {
    $login = $row.login
    try {
        Invoke-RestMethod -Method Get -Uri "$base/users/$([uri]::EscapeDataString($login))" -Headers $headers | Out-Null
        Write-Host "exists  $login"
        $skipped++
        continue
    } catch {
        if ($_.Exception.Response.StatusCode.value__ -ne 404) { Write-Warning "lookup failed for ${login}: $_"; $failed++; continue }
    }

    $oktaProfile = [ordered]@{}
    foreach ($p in $row.PSObject.Properties) { if ($p.Value) { $oktaProfile[$p.Name] = $p.Value } }
    $body = @{ profile = $oktaProfile } | ConvertTo-Json -Depth 4

    if ($PSCmdlet.ShouldProcess($login, 'Create STAGED Okta user')) {
        try {
            $u = Invoke-RestMethod -Method Post -Uri "$base/users?activate=false" -Headers $headers `
                 -ContentType 'application/json' -Body $body
            Write-Host "created $login ($($u.status))"
            $created++
        } catch {
            Write-Warning "create failed for ${login}: $_"
            $failed++
        }
    }
}
Write-Host "Created $created, skipped $skipped existing, failed $failed."
