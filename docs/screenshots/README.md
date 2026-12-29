# Screenshots

Evidence from the live lab run. Blur the Okta org URL, tenant ID and any token before saving.

| File | Shows |
|---|---|
| `01-entra-users.png` | Fake users seeded into the Entra ID lab tenant (32 users) |
| `01b-entra-groups.png` | Security groups in the Entra ID lab tenant (13 groups) |
| `02-entra-app-permissions.png` | App registration with read-only Graph permissions, admin consent granted |
| `03-transform-output.png` | Terminal output of `transform.py` with the summary |
| `04-excluded-csv.png` | `excluded.csv` opened, showing the 6 accounts held back |
| `05-okta-policies.png` | Authenticator enrollment policy with Okta Verify required |
| `06-okta-staged-users.png` | Okta People list with users in Staged status |
| `07-okta-groups.png` | `OKTA-*` groups with member counts |
| `08-validate-pass.png` | `validate.py` with all checks passing |
| `09-okta-active-users.png` | Users Active after cutover |
| `10-okta-verify-enroll.png` | A test user enrolling Okta Verify |
| `11-oidc-sso.png` | Successful SSO to the test OIDC app |
| `12-leaver-system-log.png` | Okta System Log showing session clear + deactivate for a leaver |
| `13-client-report.png` | Client report: summary and every held-back account with its reason |
| `13b-client-report-groups.png` | Client report: groups not migrated and the new Okta groups |
| `13c-client-report-signoff.png` | Client report: go-live sign-off checklist |
