"""Build a migration report a client or manager can read.

Pulls together whatever the other steps left in out/ (plan, exclusions,
import log, validation, lifecycle audit) into one Markdown file with
the numbers, every account that was held back and why, and a sign-off list.

Usage:
    python scripts/python/report.py --client "Bluebonnet Logistics"

Writes:
    out/migration_report.md
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path

from common import DEFAULT_OUT, add_common_args, init, log, read_csv


def _maybe(path: Path) -> list[dict]:
    return read_csv(path) if path.exists() else []


def _table(headers: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in r) + " |" for r in rows]
    return out


def build(plan_dir: Path, client: str) -> str:
    summary = json.loads((plan_dir / "transform_summary.json").read_text(encoding="utf-8"))
    excluded = _maybe(plan_dir / "excluded.csv")
    skipped = _maybe(plan_dir / "skipped_groups.csv")
    groups = _maybe(plan_dir / "okta_groups.csv")
    members = _maybe(plan_dir / "okta_memberships.csv")
    imported = _maybe(plan_dir / "import_log.csv")
    validation = _maybe(plan_dir / "validation_report.csv")
    audit = _maybe(plan_dir / "lifecycle_audit.csv")

    lines = [f"# Identity migration report: {client}", "", f"Entra ID to Okta. Generated {date.today().isoformat()}.", ""]

    lines += ["## At a glance", ""]
    lines += _table(["Item", "Count"], [
        ["Users found in Entra ID", summary["source_users"]],
        ["Users moving to Okta", summary["users_to_migrate"]],
        ["Users held back (see below)", summary["users_excluded"]],
        ["Groups moving to Okta", summary["groups_to_migrate"]],
        ["Groups left in Microsoft 365 or rebuilt by hand", summary["groups_skipped"]],
        ["Group memberships", summary["memberships_to_add"]],
    ])
    balanced = summary["source_users"] == summary["users_to_migrate"] + summary["users_excluded"]
    lines += ["", f"Every account is accounted for: **{'yes' if balanced else 'NO, investigate before go-live'}**.", ""]

    lines += ["## Accounts held back, and why", "", "Nothing here moves until someone signs off on it.", ""]
    lines += _table(["Account", "Reason"], [[e["userPrincipalName"], e["reason"]] for e in excluded]) if excluded else ["None."]
    lines += [""]

    if skipped:
        lines += ["## Groups not migrated", ""]
        lines += _table(["Group", "Reason"], [[s["group"], s["reason"]] for s in skipped])
        lines += [""]

    if groups:
        counts = Counter(m["group"] for m in members)
        lines += ["## Okta groups", ""]
        lines += _table(["Okta group", "Members", "Came from"], [[g["name"], counts.get(g["name"], 0), g["sourceGroup"]] for g in groups])
        lines += [""]

    if imported:
        res = Counter((r["object"], r["result"]) for r in imported)
        lines += ["## Import", ""]
        lines += _table(["Object", "Result", "Count"], [[o, r, n] for (o, r), n in sorted(res.items())])
        lines += [""]
    else:
        lines += ["## Import", "", "Not run against Okta yet (plan only).", ""]

    if validation:
        fails = [v for v in validation if v["status"] == "FAIL"]
        lines += ["## Validation", "", f"{len(validation)} checks, **{len(fails)} failed**.", ""]
        if fails:
            lines += _table(["User", "Check", "Expected", "Actual"], [[f["login"], f["check"], f["expected"], f["actual"]] for f in fails[:25]])
            lines += [""]

    if audit:
        lines += ["## Lifecycle actions (audit trail)", ""]
        lines += _table(["When (UTC)", "Action", "User", "Detail", "Applied"], [[a["timestamp_utc"], a["action"], a["login"], a["detail"], a["applied"]] for a in audit[-25:]])
        lines += [""]

    lines += ["## Sign-off before go-live", ""]
    lines += [
        "- [ ] Business owner reviewed every held-back account",
        "- [ ] Managers confirmed stale accounts (keep, or offboard)",
        "- [ ] Admin access rebuilt by hand with least privilege",
        "- [ ] MFA enrollment policy live before any user is activated",
        "- [ ] Validation shows 0 failed checks",
        "- [ ] Users told what the activation email looks like and who to call",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--client", default="Bluebonnet Logistics")
    parser.add_argument("--out-file", help="where to write the report (default out/migration_report.md)")
    add_common_args(parser)
    args = parser.parse_args()
    init(args)

    plan_dir = Path(args.plan_dir)
    target = Path(args.out_file) if args.out_file else plan_dir / "migration_report.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(build(plan_dir, args.client), encoding="utf-8")
    log.info("Report written to %s", target)


if __name__ == "__main__":
    main()
