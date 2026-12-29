# Attribute mapping

Defined in `config/attribute_map.json`. Change the JSON, not the code.

| Okta profile attribute | Entra ID (Graph) attribute | Notes |
|---|---|---|
| `login` | `userPrincipalName` | Must be email format. Optional domain rewrite in `migration_rules.json`. |
| `email` | `mail` | Falls back to UPN when `mail` is empty (common for unlicensed users). |
| `firstName` | `givenName` | Required. Missing value sends the user to `excluded.csv`. |
| `lastName` | `surname` | Required. |
| `displayName` | `displayName` | |
| `title` | `jobTitle` | |
| `department` | `department` | Also drives the department group in JML moves. |
| `employeeNumber` | `employeeId` | Good stable key for HR-driven provisioning later. |
| `mobilePhone` | `mobilePhone` | |
| `manager` | `manager.userPrincipalName` | Cleared if the manager is not also migrating. |

## Not mapped on purpose

| Entra attribute | Reason |
|---|---|
| `officeLocation` | No matching Okta base attribute. Would need a custom profile attribute. |
| `id` (object ID) | Okta issues its own IDs. Kept in the export for traceability. |
| Passwords | Never exported. Users set a new password and enroll MFA at activation. |
| `signInActivity.lastSignInDateTime` | Not copied to Okta. Used only by the stale account check (needs Entra ID P1/P2 and `AuditLog.Read.All`). |

## Validation rules (transform step)

1. Required: `login`, `email`, `firstName`, `lastName`.
2. Email must look like `name@domain.tld`.
3. Login and email must be unique across the plan (catches alias and duplicate accounts).
4. Counts must balance: Entra users = planned + excluded.
