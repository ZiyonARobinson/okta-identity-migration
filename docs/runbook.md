# Migration runbook

## Phase 0: Prep
- [ ] One env file per client tenant (`.env.clientA`), passed to every script with `--env-file`
- [ ] Okta org ready, API token created by a dedicated admin account (not a personal one)
- [ ] Entra app registration with read-only Graph permissions, admin consent granted
- [ ] `.env` filled in locally, confirmed git-ignored
- [ ] Policies built in Okta first (see `policies.md`), so users land under MFA on day one

## Phase 1: Discover and plan
1. `python scripts/python/export_entra.py`
2. `python scripts/python/transform.py` (on a free Okta org add `--lab-mailbox you@yourdomain.com`, see the README)
3. Review `out/excluded.csv` and `out/skipped_groups.csv` with the business owner.
   Fix data in Entra (for example a missing last name), then re-run steps 1 and 2.
4. `python scripts/python/validate.py --offline` must show `"balanced": true`.
5. `python scripts/python/report.py --client "Client name"` and send `out/migration_report.md` to the business owner.
   Stale accounts (no sign-in for 90+ days) need their manager's answer: keep, or offboard.

## Phase 2: Pilot (IT department only)
1. Copy only IT users into a pilot plan or test against a few rows first.
2. `python scripts/python/import_okta.py` (dry run), read the output, then `--apply`.
3. Activate pilot users, confirm sign-in, MFA enrollment and app access.

## Phase 3: Bulk import (users stay STAGED)
1. `python scripts/python/import_okta.py --apply`
2. `python scripts/python/validate.py` must pass every check.

## Phase 4: Cutover
1. Freeze changes in Entra (no new hires or moves during the window).
2. Re-run export, transform and import to catch anything that changed (import is idempotent).
3. `python scripts/python/lifecycle.py cutover --apply` (activates users, sends activation email).
   In the free lab org (10 active users max) use `--department IT --max 5` for a pilot instead.
4. Communicate: what the email looks like, how to enroll Okta Verify, who to call.

## Phase 5: Hypercare
- Watch Okta System Log for failed sign-ins and MFA enrollment drop-off.
- Daily: re-run `validate.py` for the first week.

## Rollback
| When | How |
|---|---|
| Before cutover | `python scripts/python/rollback.py` (dry run), then `--apply`. Deletes only the users and groups the import created, and only users still `STAGED`. Entra was never changed. |
| After cutover | Entra accounts are still enabled, so users can fall back to Microsoft sign-in while issues are fixed. Suspend affected Okta users with `lifecycle.py leaver` (without `--deactivate`). |

## Success criteria
- 100% of planned users present in Okta with matching attributes and groups
- 0 excluded accounts without a documented reason
- 0 privileged groups migrated automatically
- MFA required for every migrated user
