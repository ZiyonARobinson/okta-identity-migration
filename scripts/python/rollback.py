"""Roll back an import BEFORE cutover.

Reads out/import_log.csv and undoes only what that import created:
    - users it created that are still STAGED (never activated) are deleted
    - groups it created are deleted
Anything that already existed, or any user who was activated, is left alone
and listed so a person can decide. Entra ID is never touched.

Usage:
    python scripts/python/rollback.py            # dry run
    python scripts/python/rollback.py --apply    # delete

Writes:
    out/rollback_log.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

from common import DEFAULT_OUT, ApiError, OktaClient, add_common_args, init, log, read_csv, write_csv

FIELDS = ["object", "name", "id", "action", "result", "detail"]


def plan(import_log: list[dict]) -> tuple[list[dict], list[dict]]:
    users = [r for r in import_log if r["object"] == "user" and r["action"] == "create" and r["result"] == "ok" and r.get("id")]
    groups = [r for r in import_log if r["object"] == "group" and r["action"] == "create" and r["result"] == "ok" and r.get("id")]
    return users, groups


def run(plan_dir: Path, apply: bool) -> list[dict]:
    log_path = plan_dir / "import_log.csv"
    if not log_path.exists():
        log.info("No out/import_log.csv yet, so nothing to roll back. Rollback only undoes an import that ran with --apply.")
        return []
    users, groups = plan(read_csv(log_path))
    okta = OktaClient.from_env() if apply else None
    results = []

    for u in users:
        row = {"object": "user", "name": u["name"], "id": u["id"]}
        if not okta:
            results.append({**row, "action": "delete if still STAGED", "result": "dry-run"})
            continue
        try:
            current = okta.get_user_by_id(u["id"])
            if not current:
                results.append({**row, "action": "delete", "result": "already gone"})
            elif current.get("status") != "STAGED":
                results.append({**row, "action": "keep", "result": "skipped", "detail": f"status {current.get('status')}, user may be signing in, decide by hand"})
            else:
                okta.delete_user(u["id"])
                results.append({**row, "action": "delete", "result": "ok"})
        except ApiError as err:
            results.append({**row, "action": "delete", "result": "error", "detail": str(err)})

    for g in groups:
        row = {"object": "group", "name": g["name"], "id": g["id"]}
        if not okta:
            results.append({**row, "action": "delete", "result": "dry-run"})
            continue
        try:
            okta.delete_group(g["id"])
            results.append({**row, "action": "delete", "result": "ok"})
        except ApiError as err:
            results.append({**row, "action": "delete", "result": "error", "detail": str(err)})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--apply", action="store_true", help="actually delete in Okta")
    add_common_args(parser)
    args = parser.parse_args()
    init(args)

    results = run(Path(args.plan_dir), args.apply)
    write_csv(Path(args.plan_dir) / "rollback_log.csv", results, FIELDS)
    errors = [r for r in results if r["result"] == "error"]
    mode = "APPLIED" if args.apply else "DRY RUN (nothing deleted, add --apply to run)"
    log.info("%s: %d actions, %d errors. See out/rollback_log.csv", mode, len(results), len(errors))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
