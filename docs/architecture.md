# Architecture

## Scenario

Bluebonnet Logistics (a made-up Texas freight company) runs its 26 identities in Microsoft Entra ID.
The parent company standardizes on Okta as the workforce identity provider.
The job: move users, groups and access into Okta with zero lost accounts, no
privileged access carried over by accident, and MFA enforced from day one.

All names in this repo are fake. The `.example` domain is reserved and never resolves.

## Flow

```mermaid
flowchart LR
    subgraph Source["Microsoft Entra ID (source)"]
        U[Users]
        G[Security groups]
        M[Memberships]
    end

    subgraph Pipeline["Migration pipeline (this repo)"]
        E[1. export_entra.py<br/>Graph API, read only]
        T[2. transform.py<br/>attribute map + rules]
        R{{excluded.csv<br/>human review}}
        I[3. import_okta.py<br/>staged users]
        V[4. validate.py<br/>reconcile + diff]
        L[5. lifecycle.py<br/>cutover + JML]
        RB[rollback.py<br/>undo before cutover]
        RP[report.py<br/>client sign-off]
    end

    subgraph Target["Okta (target)"]
        OU[Users: STAGED -> ACTIVE]
        OG[Groups: OKTA-*]
        P[Policies: MFA, session, password]
        A[Apps: OIDC test app via SSO]
    end

    U & G & M --> E --> T
    T --> R
    T --> I --> OU & OG
    OU & OG --> V
    V --> L --> OU
    I -.-> RB
    V --> RP
    OG --> P
    OG --> A
```

## Design decisions

| Decision | Why |
|---|---|
| Read-only Graph permissions for export | The source tenant is never changed by the pipeline. Least privilege. |
| Transform runs offline | The plan can be reviewed and approved before anything touches Okta. |
| Users created `STAGED`, activated at cutover | Nobody gets an activation email or can sign in before go-live. Easy rollback: delete staged users. |
| Disabled, guest, service and break-glass accounts excluded | Leavers should not be reborn in a new system. Guests belong in a B2B flow. Emergency and service accounts are rebuilt by hand. |
| Privileged group (`SG-Entra-Global-Admins`) not migrated | Admin rights are re-granted on purpose with least privilege, never copied. |
| Microsoft 365 / mail groups skipped | They are collaboration objects that stay in M365, not access groups. |
| Groups renamed `SG-*` to `OKTA-*` | Makes it obvious in audits which system a group lives in. |
| Idempotent import | Safe to re-run after fixing one bad row, no duplicates. |
| Stale accounts (no sign-in for 90+ days) held | Unused accounts are a top target for attackers. The manager confirms before they move. |
| Rollback only touches what the import created | An undo should never delete something that was already there or someone already signing in. |
| `--env-file` per client tenant | Same tool, many tenants, no code edits. How an MSP actually works. |
| Client report | The migration isn't done until the business owner can read it and sign off. |
| Secrets from environment variables only | Nothing sensitive can be committed. `.env` is git-ignored. |
| Audit CSV for every lifecycle action | Who did what and when, for access reviews. |
