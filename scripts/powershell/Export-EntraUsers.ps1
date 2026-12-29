<#
.SYNOPSIS
    Export users, security groups and memberships from Microsoft Entra ID to CSV.

.DESCRIPTION
    PowerShell version of export_entra.py for admins who live in PowerShell.
    Uses the Microsoft Graph PowerShell SDK with delegated, read-only scopes,
    so you sign in interactively as an admin of your LAB tenant. No secret is stored.

    Output matches the Python transform step, so you can run:
        .\Export-EntraUsers.ps1
        python scripts/python/transform.py

.EXAMPLE
    Install-Module Microsoft.Graph.Users, Microsoft.Graph.Groups -Scope CurrentUser
    .\scripts\powershell\Export-EntraUsers.ps1 -TenantId <tenant-id> -OutDir .\out
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$TenantId,
    # Sign in with a code at microsoft.com/devicelogin instead of the Windows pop-up (WAM).
    # Use this if the pop-up shows 'server_error', which happens with personal Outlook accounts.
    [switch]$UseDeviceCode,
    [string]$OutDir = (Join-Path $PSScriptRoot '..\..\out')
)

$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null

$connect = @{ TenantId = $TenantId; Scopes = @('User.Read.All', 'Group.Read.All', 'GroupMember.Read.All'); NoWelcome = $true }
if ($UseDeviceCode) { $connect.UseDeviceCode = $true }
Connect-MgGraph @connect

$props = 'id', 'userPrincipalName', 'mail', 'givenName', 'surname', 'displayName', 'jobTitle',
         'department', 'employeeId', 'mobilePhone', 'officeLocation', 'accountEnabled', 'userType'

Write-Host 'Exporting users...'
$users = Get-MgUser -All -Property $props -ExpandProperty 'manager($select=userPrincipalName)' |
    Select-Object id, userPrincipalName, mail, givenName, surname, displayName, jobTitle, department,
        employeeId, mobilePhone, officeLocation, accountEnabled, userType,
        @{ Name = 'managerUpn'; Expression = { $_.Manager.AdditionalProperties['userPrincipalName'] } }
$users | Export-Csv (Join-Path $OutDir 'entra_users.csv') -NoTypeInformation -Encoding UTF8

Write-Host 'Exporting groups...'
$groups = Get-MgGroup -All -Property id, displayName, description, securityEnabled, mailEnabled |
    Select-Object id, displayName, description, securityEnabled, mailEnabled
$groups | Export-Csv (Join-Path $OutDir 'entra_groups.csv') -NoTypeInformation -Encoding UTF8

Write-Host 'Exporting group memberships...'
$members = foreach ($g in $groups) {
    Get-MgGroupMemberAsUser -GroupId $g.id -All -Property userPrincipalName |
        ForEach-Object { [pscustomobject]@{ groupDisplayName = $g.displayName; userPrincipalName = $_.UserPrincipalName } }
}
$members | Export-Csv (Join-Path $OutDir 'entra_group_members.csv') -NoTypeInformation -Encoding UTF8

Write-Host ("Done: {0} users, {1} groups, {2} memberships -> {3}" -f @($users).Count, @($groups).Count, @($members).Count, (Resolve-Path $OutDir))
Disconnect-MgGraph | Out-Null
