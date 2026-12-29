# Identity migration report: Bluebonnet Logistics

Entra ID to Okta. Generated 2026-12-29.

## At a glance

| Item | Count |
|---|---|
| Users found in Entra ID | 26 |
| Users moving to Okta | 18 |
| Users held back (see below) | 8 |
| Groups moving to Okta | 9 |
| Groups left in Microsoft 365 or rebuilt by hand | 2 |
| Group memberships | 49 |

Every account is accounted for: **yes**.

## Accounts held back, and why

Nothing here moves until someone signs off on it.

| Account | Reason |
|---|---|
| fatima.haddad@bluebonnetlogistics.example | stale: no sign-in for 90+ days, last 2026-08-30 (hold until the manager confirms) |
| victor.osei@bluebonnetlogistics.example | stale: no sign-in for 90+ days, last 2026-07-14 (hold until the manager confirms) |
| rachel.stone@bluebonnetlogistics.example | disabled in Entra ID (leaver, do not migrate) |
| imani@bluebonnetlogistics.example | missing required: lastName (fix in Entra, re-export) |
| tbecker@bluebonnetlogistics.example | duplicate email with tom.becker@bluebonnetlogistics.example (likely an old or alias account) |
| breakglass01@bluebonnetlogistics.example | non-human or emergency account (UPN starts with 'breakglass') |
| svc-scanner@bluebonnetlogistics.example | non-human or emergency account (UPN starts with 'svc-') |
| jordan_partnerfreight.example#EXT#@bluebonnetlogistics.example | guest account (B2B partner, handled outside workforce migration) |

## Groups not migrated

| Group | Reason |
|---|---|
| SG-Entra-Global-Admins | privileged group, rebuild by hand with least privilege |
| Bluebonnet Newsletter | not a security group (Microsoft 365 / distribution group stays in M365) |

## Okta groups

| Okta group | Members | Came from |
|---|---|---|
| OKTA-All-Staff | 18 | SG-All-Staff |
| OKTA-Operations | 3 | SG-Operations |
| OKTA-Dispatch | 4 | SG-Dispatch |
| OKTA-Finance | 3 | SG-Finance |
| OKTA-HR | 2 | SG-HR |
| OKTA-IT | 3 | SG-IT |
| OKTA-Sales | 3 | SG-Sales |
| OKTA-People-Managers | 7 | SG-People-Managers |
| OKTA-VPN-Users | 6 | SG-VPN-Users |

## Import

Not run against Okta yet (plan only).

## Sign-off before go-live

- [ ] Business owner reviewed every held-back account
- [ ] Managers confirmed stale accounts (keep, or offboard)
- [ ] Admin access rebuilt by hand with least privilege
- [ ] MFA enrollment policy live before any user is activated
- [ ] Validation shows 0 failed checks
- [ ] Users told what the activation email looks like and who to call
