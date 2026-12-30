# Entra ID to Okta Identity Migration

![tests](https://github.com/ZiyonARobinson/okta-identity-migration/actions/workflows/tests.yml/badge.svg)

Moving a company's logins from **Microsoft Entra ID** to **Okta** the way an MSP would have to do it on
a real client: scripted, checked, safe to re-run, easy to undo, and with a report the client can sign off on.

Built by Ziyon Robinson on free tiers with fake users. No real company or client data is in this repo.

---

## In plain English

Every company has a system that decides **who you are** and **what you're allowed into**. When you sign in to
work email, the HR site or the payroll app, that system checks your password, asks for the code on your phone,
and lets you in (or doesn't).

Microsoft's version is called **Entra ID**. Another popular one is **Okta**. Sometimes a company has to move from
one to the other, for example after it gets bought by a company that runs Okta.

That move sounds simple: copy everyone over. It isn't. If you copy blindly, you also copy:

- people who **already left** the company, now able to sign in again
- **old duplicate accounts** for the same person
- **admin powers** that nobody remembers giving out
- accounts **nobody has used in months**, which are exactly what attackers look for

This project does the move carefully. It copies the people who should move, **holds back the ones who
shouldn't and writes down why**, turns on phone-code sign-in (MFA) before anyone can log in, checks that
everyone landed with the right access, and can undo the whole thing if something goes wrong.

New to these terms? There's a [glossary](#glossary) at the bottom.

---

## For recruiters and hiring managers

| What this shows | Where to see it |
|---|---|
| Identity lifecycle: joiner, mover, leaver | [`lifecycle.py`](scripts/python/lifecycle.py), [`docs/jml.md`](docs/jml.md) |
| Least privilege and access review thinking | Held-back accounts below, [`transform.py`](scripts/python/transform.py) |
| MFA and access policy design | [`docs/policies.md`](docs/policies.md) |
| Working with APIs (Microsoft Graph, Okta) | [`export_entra.py`](scripts/python/export_entra.py), [`common.py`](scripts/python/common.py) |
| PowerShell automation for Microsoft 365 | [`scripts/powershell`](scripts/powershell) |
| Change management: dry run, runbook, rollback | [`docs/runbook.md`](docs/runbook.md), [`rollback.py`](scripts/python/rollback.py) |
| Writing for a client, not just for engineers | [`docs/sample-report.md`](docs/sample-report.md) |
| Testing and CI | [`tests/`](tests), GitHub Actions badge above |
| Secure handling of secrets | `.env.example`, nothing hard-coded |

---

## Why I built this

Identity is the new perimeter. There's no office firewall around remote work, cloud apps and phones anymore.
The login **is** the front door, and whoever controls who gets a login controls the company's risk.

I see that up close every day. I work the service desk at an MSP, in Microsoft Entra and Microsoft 365 across a
lot of different client tenants: creating users, fixing group access, onboarding and offboarding. What goes wrong
is almost never the button you click. It's the account nobody remembered: the leaver who never got disabled, the
old alias that still has access, the offboarding where the account was turned off but mail forwarding was still on.

Most migration demos stop at "I called an API and the users showed up." I wanted to build the version that
answers the questions a CISO, an auditor and a client owner would actually ask:

- **Who did we not move, and why?**
- **Could anyone sign in before we were ready?**
- **How do we prove nothing got lost?**
- **If it breaks at 4 PM on a Friday, how fast can we undo it?**

That's the bar for this project, and it's the bar I'm holding myself to as I move into identity and access
management (SC-300 is next).

---

## How I think about identity

These are the principles the whole project is built on:

1. **Every account needs an owner and a reason to exist.** If nobody can say why it's there, it doesn't move.
2. **Access comes from groups, never from one-off favors.** That's what makes joiner, mover and leaver clean.
3. **Admin rights are earned again, not inherited.** Privilege gets rebuilt on purpose, every time.
4. **Security before convenience, and before go-live.** MFA is on before the first user can sign in.
5. **If you can't undo it, you're not ready to do it.** Every change has a practice run and a rollback.
6. **If it isn't written down, it didn't happen.** Every decision and every action leaves a record.
7. **Explain it so the client gets it.** A migration isn't done until the business owner can read the report and sign it.

---

## How it works

```mermaid
flowchart LR
    A[Entra ID<br/>users, groups, members] -->|1. export| B[CSV snapshot]
    B -->|2. transform + rules| C[Okta import plan]
    B --> X{{Held back<br/>with a reason}}
    C -->|3. import, users STAGED| D[Okta]
    D -->|4. validate| E[Every user + group checked]
    E -->|5. cutover + JML| F[Users ACTIVE under MFA]
    D -.->|rollback before cutover| C
    E --> R[Client report]
```

| Step | In plain English | Under the hood |
|---|---|---|
| **1. Export** | Take a snapshot of every user and group in the old system. | `export_entra.py` / `Export-EntraUsers.ps1`: Microsoft Graph, read-only app permissions, pages through `/users` and `/groups`, optional `signInActivity`. |
| **2. Transform** | Decide who moves and who doesn't, and translate each person's info into Okta's format. | `transform.py`: attribute map in JSON, rule engine for disabled, guest, service, break-glass, stale, duplicates and missing data. Fully offline. |
| **3. Import** | Create everyone in Okta, but keep them switched off for now. | `import_okta.py` / `Import-OktaUsers.ps1`: Okta Users and Groups API, `activate=false`, idempotent lookups, retry on HTTP 429 using `X-Rate-Limit-Reset`. |
| **4. Validate** | Double-check nobody got lost and everyone has the right access. | `validate.py`: count reconciliation, then a per-user diff of profile attributes and group membership. |
| **5. Go live** | Turn people on, starting with a small test group. Then handle new hires, job changes and people leaving. | `lifecycle.py`: staged to active with activation email, department pilot, JML with session revoke, audit CSV. |
| **Undo** | If something's wrong before go-live, remove only what we added. | `rollback.py`: deletes only objects the import created, skips anyone already active. |
| **Report** | One page the client can read and sign. | `report.py`: Markdown summary with exceptions and a go-live checklist. |

---

## What gets held back, and why

This is the part I care about most. On the sample data, **26 accounts go in, 18 move and 8 are held back**,
and each one has a written reason:

| Account | Why it doesn't move |
|---|---|
| 2 people with no sign-in for 90+ days | Unused accounts are how old access sticks around. Hold until their manager confirms. |
| Someone who already left (disabled) | A former employee shouldn't come back to life in the new system. |
| An old second account for the same person | Would give one person two logins. |
| Someone missing a last name | Bad data in the old system. Fix it there first. |
| The emergency "break-glass" admin | Emergency access gets set up by hand in each system, never copied. |
| A scanner's service account | It's a machine, not a person. It gets its own kind of access. |
| An outside partner (guest) | Partners get access through a separate process. |

Groups: the **Global Admins** group is not copied, because admin rights should be handed out again on purpose,
not inherited. The company newsletter group stays in Microsoft 365 because it's for email, not access.

Full sample output: [`docs/sample-report.md`](docs/sample-report.md)

![Client report generated from the sample data](docs/screenshots/13-client-report.png)

---

## Live lab run (December 2026)

I ran the whole pipeline against a real Entra ID lab tenant and a real Okta Integrator org.

| Step | Result |
|---|---|
| Export from Entra ID | 32 users, 13 groups, 66 memberships |
| Transform | 21 users and 11 groups ready, 11 users held back (break-glass, service, guest, disabled, missing data) |
| Dry run, then import | 87 actions, 0 errors. Everyone landed **staged** |
| Validate | Counts balance (32 = 21 + 11) and 147 attribute checks, 0 failed |
| Policies | Okta Verify required, SMS off, MFA at every sign-in, 12 hour sessions |
| Pilot cutover | 3 IT users switched on first, no emails sent |
| Joiner, mover, leaver | New hire created with groups, a department move swapped groups, a leaver signed out and deactivated |

What the live run taught me that sample data didn't:
- The first import rejected all 21 users. The log showed a free Okta org only accepts emails on the sign-up domain, so I added `--lab-mailbox` to the transform instead of editing data by hand.
- Two accounts for the same person came through because one had no email. In a real project that goes to the manager before go-live.
- The stale-account check needs sign-in data, which needs an Entra ID P1 license, so a plain lab can't hold those accounts back.

---

## Built for MSP work

- **One settings file per client.** Every script takes `--env-file .env.clientA`, so the same tool runs against
  different client tenants without editing code.
- **Practice run first, always.** Nothing changes in Okta unless you add `--apply`.
- **Safe to run twice.** Fix one bad row and re-run. Nothing gets duplicated.
- **An undo that can't hurt anyone.** Rollback only removes what the import created, and skips anyone already signing in.
- **A report the client can sign.** Numbers, exceptions with reasons, and a go-live checklist.
- **A paper trail.** Every new hire, move and departure is logged with who did it and when.

## Security choices

- The export only has **read** access, so the old system is never changed
- New Okta users start **staged** (switched off), so nobody can sign in or gets an email before go-live
- **MFA is required before anyone is turned on**: Okta Verify required, text-message codes off (easy to steal by SIM swap)
- When someone leaves, they're **signed out everywhere first**, then suspended or deactivated
- Passwords and API tokens only live in a local `.env` file that never gets uploaded

---

## Try it in 2 minutes (no accounts needed)

```bash
python scripts/python/export_entra.py --sample
python scripts/python/transform.py
python scripts/python/import_okta.py          # practice run, changes nothing
python scripts/python/validate.py --offline
python scripts/python/report.py               # writes out/migration_report.md
python -m unittest discover -s tests -v       # 13 tests
```

Needs Python 3.9 or newer. Nothing else to install.

## Run it for real

1. Load the fake users into a lab Entra tenant: `scripts/powershell/New-LabUsers.ps1 -TenantDomain yourlab.onmicrosoft.com -TenantId <your tenant ID>`
2. Copy `.env.example` to `.env` and fill in your Entra app registration and Okta org details.
3. Build the Okta security policies first: [`docs/policies.md`](docs/policies.md)
4. Follow the runbook: [`docs/runbook.md`](docs/runbook.md)

The free Okta org allows **10 active users**. Staged users don't count, so the lab stages everyone and turns on a
small pilot: `lifecycle.py cutover --department IT --max 5 --apply`.

A free Okta org also only accepts user emails on the same domain as the person who signed up. Run the transform with
`--lab-mailbox you@yourdomain.com` and every user gets a plus-address like `you+dana.whitfield@yourdomain.com`.
Their Okta login stays their real UPN. I found this one the hard way: the first live import created every group and
rejected all 21 users, and the error log pointed straight at the cause.

---

## Glossary

| Term | Plain English |
|---|---|
| **Identity provider (IdP)** | The system that checks who you are when you sign in. Entra ID and Okta are both IdPs. |
| **Microsoft Entra ID** | Microsoft's IdP. Used to be called Azure Active Directory. Runs sign-in for Microsoft 365. |
| **Okta** | Another IdP that many companies use to sign in to all their apps from one place. |
| **Tenant / org** | One company's private space inside Entra or Okta. |
| **MFA** | Multi-factor authentication. Your password plus something else, like an approval on your phone. |
| **SSO** | Single sign-on. Sign in once, get into many apps without typing your password again. |
| **API** | A way for a script to talk to a system directly instead of clicking around a website. |
| **Microsoft Graph** | Microsoft's API for reading and changing things in Entra ID and Microsoft 365. |
| **Group** | A bucket of users. Give the group access and everyone in it gets it. Much easier than one person at a time. |
| **Staged** | Account exists in Okta but is switched off. Can't sign in yet. |
| **JML** | Joiner, mover, leaver. What happens to an account when someone is hired, changes jobs or leaves. |
| **Least privilege** | Give people only the access they need for their job, nothing extra. |
| **Break-glass account** | An emergency admin login kept for when everything else is broken. Handled very carefully. |
| **Service account** | An account used by a machine or app, not a person. |
| **Stale account** | An account nobody has signed in to for a long time. A favorite target for attackers. |
| **Dry run** | A practice run that shows what would happen without changing anything. |
| **Idempotent** | Safe to run more than once. The second run doesn't create duplicates. |
| **Rollback** | Undoing a change to get back to how things were. |
| **Cutover** | The moment you switch from the old system to the new one. |
| **MSP** | Managed service provider. A company that runs IT for lots of other companies. |

---

## Docs

- [Architecture and design decisions](docs/architecture.md)
- [Attribute mapping](docs/attribute-mapping.md)
- [Migration runbook and rollback](docs/runbook.md)
- [Okta policy design](docs/policies.md)
- [Joiner, mover, leaver](docs/jml.md)
- [Sample client report](docs/sample-report.md)
- [Screenshots from the live lab](docs/screenshots)

## What I'm taking from this

- A migration is a data-quality project first. Deciding what **not** to move is the real work.
- Staging users and building MFA policies before go-live takes most of the risk out of cutover day.
- Admin access should be rebuilt on purpose, never copied.
- Scripts you can safely re-run, plus a real undo, are what make a change safe on a live client.
- Groups, not one-off access, are what keep new hires, job changes and departures clean.

## Stack

Microsoft Entra ID · Microsoft Graph · Okta (Universal Directory, groups, authenticators, policies, OIDC) ·
Python 3 · PowerShell 7 with the Microsoft Graph SDK · GitHub Actions

## About me

I'm **Ziyon Robinson**. I went from loading roofs to accounts receivable in healthcare to IT, and now I support
users across a lot of client companies at an MSP, living in Microsoft Entra and Microsoft 365 every day.

- CompTIA **Security+** and **Network+**
- B.S. in **Computer Science, Cybersecurity** (in progress)
- Next up: **Microsoft SC-300**, Identity and Access Administrator

I'm building toward identity and access management because that's where security actually gets decided: who gets
in, what they can touch, and how fast it gets taken away when it should. This repo is how I work: practical,
careful with access, and clear enough that anyone in the room can follow it.

All people, companies and domains in this repo are fictional.
