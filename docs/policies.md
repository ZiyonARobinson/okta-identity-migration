# Okta policy design

Built in the Okta Admin Console before any user is imported, so every migrated
user lands under these rules on day one.

## Authenticators
| Authenticator | Use |
|---|---|
| Password | Knowledge factor. Required at enrollment. |
| Okta Verify (push + TOTP) | Main possession factor. Required for everyone. |
| Email | Recovery only, not a sign-in factor. |
| Phone (SMS) | Off. SMS is the weakest factor and easy to SIM-swap. |

## Authenticator enrollment policy
- Assigned to: `OKTA-All-Staff`
- Okta Verify: **Required**
- Password: **Required**
- Phone: **Disabled**

## Password policy (OKTA-All-Staff)
- Minimum 14 characters, no common passwords, no parts of the username
- Lockout after 10 failed attempts
- Self-service recovery with Okta Verify, not SMS

## Global session policy
- Default rule: MFA required at sign-in, session lifetime 12 hours
- Rule for `OKTA-IT` (admins): MFA every sign-in, session lifetime 2 hours

## App sign-on (authentication) policy
- Rule 1: `OKTA-IT` must use Okta Verify (possession factor), every time
- Rule 2: Everyone else: password + Okta Verify, re-auth every 12 hours
- Catch-all: deny

## Why this order matters
If users are imported first and policies are built after, there is a window where
accounts exist with weaker rules. Policy first, users second.
