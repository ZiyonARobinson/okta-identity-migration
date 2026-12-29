# Entra ID to Okta Identity Migration

Migrating a company's workforce identities (users, groups, memberships and access policies)
from **Microsoft Entra ID** to **Okta**, with a scripted, repeatable pipeline, a cutover runbook,
MFA-first policies and joiner/mover/leaver automation.

Built on free tiers only (Okta Integrator Free Plan + a free Entra ID tenant) with fake users.
No real company or client data is used anywhere in this repo.

## The problem

Bluebonnet Logistics (fictional) keeps its 26 identities in Entra ID. Its parent company runs
Okta, so Bluebonnet has to move over. A migration like this usually goes wrong in a few ways:

- leavers and old alias accounts get copied over and come back to life
- admin rights get copied instead of re-granted on purpose
- users get activation emails before policies and MFA are ready
- nobody can prove afterward that every account landed with the right access

This project handles each of those on purpose.

## What it does

| Step | Script | What happens |
|---|---|---|
| 1. Export | `export_entra.py` / `Export-EntraUsers.ps1` | Pulls users, security groups and memberships from Microsoft Graph (read only). |
| 2. Transform | `transform.py` | Maps attributes, applies migration rules, flags anything that should not move. Runs offline. |
| 3. Import | `import_okta.py` / `Import-OktaUsers.ps1` | Creates `OKTA-*` groups and **staged** users, adds memberships. Dry run by default, idempotent. |
| 4. Validate | `validate.py` | Reconciles counts and diffs every user's attributes and groups against the plan. |
| 5. Cutover + JML | `lifecycle.py` | Activates staged users at go-live, then handles joiners, movers and leavers with an audit log. |

Architecture diagram and design decisions: [`docs/architecture.md`](docs/architecture.md)

## Tech

- **Identity:** Microsoft Entra ID, Okta (Universal Directory, groups, authenticators, policies, OIDC app)
- **APIs:** Microsoft Graph v1.0, Okta Management API (Users, Groups, Lifecycle, Sessions)
- **Code:** Python 3 (standard library only), PowerShell 7 with the Microsoft Graph SDK
- **Quality:** unit tests + GitHub Actions running the full pipeline in dry-run mode on every push

## Quick start (no tenant needed)

```bash
python scripts/python/export_entra.py --sample   # load the fake Entra export
python scripts/python/transform.py               # build the migration plan
python scripts/python/import_okta.py             # dry run: shows every change, makes none
python scripts/python/validate.py --offline      # counts must balance
python -m unittest discover -s tests -v
```

## Running it for real

1. Seed a lab Entra tenant with the fake users: `New-LabUsers.ps1 -TenantDomain yourlab.onmicrosoft.com`.
2. Copy `.env.example` to `.env` and fill in your Entra app registration and Okta org values.
   `.env` is git-ignored. Tokens never go in code.
3. Build the Okta policies first ([`docs/policies.md`](docs/policies.md)).
4. The free Okta org allows **10 active users**. Staged users don't count, so the lab imports
   all 20 as staged and activates a pilot (`lifecycle.py cutover --department IT --max 5`).
5. Follow the runbook ([`docs/runbook.md`](docs/runbook.md)): export, transform, review,
   import with `--apply`, validate, then `lifecycle.py cutover --apply`.

## Results (sample data, dry run)

| Metric | Count |
|---|---|
| Users in Entra ID | 26 |
| Users planned for Okta | 20 |
| Users held back with a documented reason | 6 |
| Security groups migrated (renamed `SG-*` to `OKTA-*`) | 9 |
| Groups skipped on purpose | 2 |
| Group memberships to add | 53 |
| Count reconciliation | Balanced (26 = 20 + 6) |
| Unit tests | 8 passing |

The 6 accounts held back, and why:

| Account type | Reason |
|---|---|
| Disabled user | Leaver. Should not come back to life in Okta. |
| Missing last name | Bad source data. Fix in Entra, re-export. |
| Old alias account with a duplicate email | Would create a duplicate identity. |
| Break-glass account | Emergency access is rebuilt by hand per system, never synced. |
| Service account | Non-human. Moves to a service app or API token, not a person record. |
| B2B guest | Partner access belongs in a separate B2B flow. |

Skipped groups: the Global Admins group (privileged access is re-granted with least privilege, never
copied) and a Microsoft 365 newsletter group (collaboration, not access).

Screenshots from the live lab run go in [`docs/screenshots`](docs/screenshots).

## Security choices

- Read-only Graph permissions for the export, so the source tenant is never changed
- Staged users, so nobody can sign in or gets an email before cutover
- MFA (Okta Verify) required through the enrollment policy before users arrive; SMS turned off
- Privileged access never migrated automatically
- Leaver flow clears sessions first, then suspends or deactivates
- Every lifecycle action written to an audit CSV

## What I learned

- A migration is mostly a data-quality project. The scripts are the easy part, deciding what
  should **not** move is the real work.
- Staging users and building policies first removes most of the risk from cutover day.
- Admin access should be rebuilt on purpose, not copied. Copying it is how privilege creep spreads.
- Idempotent scripts matter. Being able to re-run safely after fixing one bad row saves hours.
- Groups, not one-off assignments, are what make joiner/mover/leaver clean.

## Repo layout

```
config/            attribute map + migration rules (edit these, not the code)
docs/              architecture, mapping, runbook, policies, JML, screenshots
sample-data/       fake Entra ID export (26 users, 11 groups)
scripts/python/    export, transform, import, validate, lifecycle
scripts/powershell New-LabUsers.ps1 (seed lab tenant), Export-EntraUsers.ps1, Import-OktaUsers.ps1
tests/             unit tests for the transform rules
```

## Disclaimer

Lab project for learning and portfolio use. All people, companies and domains are fictional.
