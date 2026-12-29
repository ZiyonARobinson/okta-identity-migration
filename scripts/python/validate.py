"""Step 4: Validate the migration. Source of truth is the plan built from Entra ID.

Checks, for every planned user:
    - user exists in Okta
    - key attributes match (firstName, lastName, email, department, title)
    - Okta group memberships match the plan
It also reconciles counts: Entra users = migrated + excluded.

Usage:
    python scripts/python/validate.py --offline   # reconcile counts only, no Okta needed
    python scripts/python/validate.py             # full check against your Okta org

Writes:
    out/validation_report.csv
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from common import DEFAULT_OUT, OktaClient, load_dotenv, log, read_csv, setup_logging, write_csv

CHECK_ATTRS = ["firstName", "lastName", "email", "department", "title"]
FIELDS = ["login", "check", "status", "expected", "actual"]


def reconcile(plan_dir: Path) -> dict:
    source = read_csv(plan_dir / "entra_users.csv")
    planned = read_csv(plan_dir / "okta_users.csv")
    excluded = read_csv(plan_dir / "excluded.csv")
    ok = len(source) == len(planned) + len(excluded)
    return {"entra_users": len(source), "planned": len(planned), "excluded": len(excluded), "balanced": ok}


def validate_live(plan_dir: Path) -> list[dict]:
    okta = OktaClient.from_env()
    planned = read_csv(plan_dir / "okta_users.csv")
    expected_groups = defaultdict(set)
    for m in read_csv(plan_dir / "okta_memberships.csv"):
        expected_groups[m["login"].lower()].add(m["group"])

    rows = []
    for p in planned:
        login = p["login"]
        user = okta.get_user(login)
        if not user:
            rows.append({"login": login, "check": "exists", "status": "FAIL", "expected": "present", "actual": "missing"})
            continue
        rows.append({"login": login, "check": "exists", "status": "PASS", "expected": "present", "actual": user.get("status", "")})
        prof = user.get("profile", {})
        for attr in CHECK_ATTRS:
            exp, act = (p.get(attr) or ""), (prof.get(attr) or "")
            rows.append({"login": login, "check": attr, "status": "PASS" if exp == act else "FAIL", "expected": exp, "actual": act})
        actual_groups = {g["profile"]["name"] for g in okta.user_groups(user["id"]) if g.get("type") == "OKTA_GROUP"}
        exp_groups = expected_groups.get(login.lower(), set())
        missing = sorted(exp_groups - actual_groups)
        rows.append({
            "login": login,
            "check": "groups",
            "status": "PASS" if not missing else "FAIL",
            "expected": ";".join(sorted(exp_groups)),
            "actual": ";".join(sorted(actual_groups)),
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--offline", action="store_true", help="only reconcile counts from the CSVs")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    setup_logging(args.verbose)
    load_dotenv()

    plan_dir = Path(args.plan_dir)
    counts = reconcile(plan_dir)
    log.info("Count reconciliation: %s", json.dumps(counts))
    if args.offline:
        if not counts["balanced"]:
            raise SystemExit("Counts do not balance. Some users were dropped without a reason.")
        return

    rows = validate_live(plan_dir)
    write_csv(plan_dir / "validation_report.csv", rows, FIELDS)
    fails = [r for r in rows if r["status"] == "FAIL"]
    log.info("%d checks, %d failed. See out/validation_report.csv", len(rows), len(fails))
    if fails or not counts["balanced"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
