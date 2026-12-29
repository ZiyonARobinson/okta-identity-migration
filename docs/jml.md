# Joiner, mover, leaver (JML)

Lifecycle after the migration is handled by `scripts/python/lifecycle.py`.
Every command is a dry run unless `--apply` is added, and every action is written to
`out/lifecycle_audit.csv` (timestamp, operator, action, user, detail).

| Event | What the script does in Okta | Why |
|---|---|---|
| **Joiner** | Creates the user ACTIVE, adds `OKTA-All-Staff` + department group | Access comes from groups, never assigned one app at a time. |
| **Mover** | Updates department/title, removes the old department group, adds the new one | Stops access creep. A mover should not keep the old team's access. |
| **Leaver (same day)** | Clears all sessions, then suspends | Signs them out everywhere right away, but keeps the account for a manager or legal hold. |
| **Leaver (final)** | Clears sessions, then deactivates | Account can no longer be used. Deactivation also unassigns apps. |

## Examples

```bash
python scripts/python/lifecycle.py joiner --login ava.patel@bluebonnetlogistics.example \
  --first Ava --last Patel --department Finance --title "AP Specialist"

python scripts/python/lifecycle.py mover --login brian.cho@bluebonnetlogistics.example --department Sales

python scripts/python/lifecycle.py leaver --login ethan.walsh@bluebonnetlogistics.example --deactivate
```

## Next step for a real environment
In production, JML should be driven by the HR system as the source of truth
(HR-driven provisioning) instead of a script someone runs by hand.
The script shows the logic that HR-driven provisioning automates.
