<#
.SYNOPSIS
    Seed a LAB Entra ID tenant with the fake Bluebonnet users, groups and memberships.

.DESCRIPTION
    Reads sample-data\*.csv, swaps the fake domain for your lab tenant's domain and creates:
      - the member users (random passwords, never shown, nobody will sign in as them)
      - the security groups and memberships
      - manager links
    Guests are skipped (inviting a guest sends a real email).
    Only run this against a lab tenant you own. It refuses anything that isn't *.onmicrosoft.com.

.EXAMPLE
    Install-Module Microsoft.Graph.Users, Microsoft.Graph.Groups -Scope CurrentUser
    .\scripts\powershell\New-LabUsers.ps1 -TenantDomain yourlab.onmicrosoft.com -TenantId <tenant-id> -WhatIf
    .\scripts\powershell\New-LabUsers.ps1 -TenantDomain yourlab.onmicrosoft.com -TenantId <tenant-id>

.NOTES
    -TenantId matters when you sign in with a personal Microsoft account (outlook.com, hotmail.com).
    Without it, Graph signs you in to Microsoft's consumer directory instead of your lab tenant,
    and every create fails with 405 MethodNotAllowed. Find it in Entra admin center > Overview > Tenant ID.
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][string]$TenantDomain,
    [Parameter(Mandatory)][string]$TenantId,
    # Sign in with a code at microsoft.com/devicelogin instead of the Windows pop-up (WAM).
    # Use this if the pop-up shows 'server_error', which happens with personal Outlook accounts.
    [switch]$UseDeviceCode,
    [string]$SampleDir = (Join-Path $PSScriptRoot '..\..\sample-data')
)

$ErrorActionPreference = 'Stop'
if ($TenantDomain -notlike '*.onmicrosoft.com') {
    throw 'Lab safety check: use your lab tenant''s *.onmicrosoft.com domain.'
}
$fake = 'bluebonnetlogistics.example'
function Convert-Upn([string]$upn) { if ($upn) { $upn -replace [regex]::Escape($fake), $TenantDomain } }

Disconnect-MgGraph -ErrorAction SilentlyContinue | Out-Null
$connect = @{ TenantId = $TenantId; Scopes = @('User.ReadWrite.All', 'Group.ReadWrite.All'); NoWelcome = $true }
if ($UseDeviceCode) { $connect.UseDeviceCode = $true }
Connect-MgGraph @connect
$ctx = Get-MgContext
if (-not $ctx -or $ctx.TenantId -ne $TenantId) {
    throw "Signed in to tenant '$($ctx.TenantId)', not your lab tenant '$TenantId'. Sign in with your lab admin account."
}
Write-Host "Signed in as $($ctx.Account) to tenant $($ctx.TenantId)"

$users = Import-Csv (Join-Path $SampleDir 'entra_users.csv') | Where-Object { $_.userType -eq 'Member' }
foreach ($u in $users) {
    $upn = Convert-Upn $u.userPrincipalName
    if (Get-MgUser -Filter "userPrincipalName eq '$upn'" -ErrorAction SilentlyContinue) { Write-Host "exists  $upn"; continue }
    $params = @{
        AccountEnabled    = ($u.accountEnabled -eq 'true')
        DisplayName       = $u.displayName
        UserPrincipalName = $upn
        MailNickname      = ($upn.Split('@')[0] -replace '[^a-zA-Z0-9\.\-_]', '')
        PasswordProfile   = @{ Password = ([guid]::NewGuid().ToString() + 'Aa1!'); ForceChangePasswordNextSignIn = $true }
        UsageLocation     = 'US'
    }
    foreach ($pair in @(@('GivenName','givenName'), @('Surname','surname'), @('JobTitle','jobTitle'),
                        @('Department','department'), @('EmployeeId','employeeId'),
                        @('MobilePhone','mobilePhone'), @('OfficeLocation','officeLocation'))) {
        if ($u.($pair[1])) { $params[$pair[0]] = $u.($pair[1]) }
    }
    if ($PSCmdlet.ShouldProcess($upn, 'Create lab user')) {
        try {
            New-MgUser @params -ErrorAction Stop | Out-Null
            Write-Host "created $upn"
        } catch {
            throw "Could not create $upn. Nothing else was attempted. Graph said: $($_.Exception.Message)"
        }
    }
}

if (-not $WhatIfPreference) {
    foreach ($u in $users | Where-Object managerUpn) {
        $user = Get-MgUser -UserId (Convert-Upn $u.userPrincipalName) -ErrorAction SilentlyContinue
        $mgr  = Get-MgUser -UserId (Convert-Upn $u.managerUpn) -ErrorAction SilentlyContinue
        if (-not $user -or -not $mgr) { Write-Warning "skipped manager link for $($u.userPrincipalName)"; continue }
        Set-MgUserManagerByRef -UserId $user.Id -BodyParameter @{ '@odata.id' = "https://graph.microsoft.com/v1.0/users/$($mgr.Id)" } -ErrorAction Stop
    }
}

$groups = Import-Csv (Join-Path $SampleDir 'entra_groups.csv') | Where-Object { $_.securityEnabled -eq 'true' }
$groupIds = @{}
foreach ($g in $groups) {
    $existing = Get-MgGroup -Filter "displayName eq '$($g.displayName)'" -ErrorAction SilentlyContinue
    if ($existing) { $groupIds[$g.displayName] = $existing.Id; continue }
    if ($PSCmdlet.ShouldProcess($g.displayName, 'Create security group')) {
        $new = New-MgGroup -DisplayName $g.displayName -Description $g.description -SecurityEnabled `
               -MailEnabled:$false -MailNickname ($g.displayName -replace '[^a-zA-Z0-9]', '') -ErrorAction Stop
        $groupIds[$g.displayName] = $new.Id
        Write-Host "created group $($g.displayName)"
    }
}

foreach ($m in Import-Csv (Join-Path $SampleDir 'entra_group_members.csv')) {
    if (-not $groupIds[$m.groupDisplayName]) { continue }
    $upn = Convert-Upn $m.userPrincipalName
    if ($PSCmdlet.ShouldProcess("$upn -> $($m.groupDisplayName)", 'Add member')) {
        $member = Get-MgUser -UserId $upn -ErrorAction SilentlyContinue
        if (-not $member) { Write-Warning "skipped $upn (user not found)"; continue }
        try { New-MgGroupMember -GroupId $groupIds[$m.groupDisplayName] -DirectoryObjectId $member.Id -ErrorAction Stop }
        catch { if ($_ -notmatch 'already exist') { throw } }
    }
}
Write-Host 'Lab tenant seeded.'
Disconnect-MgGraph | Out-Null
