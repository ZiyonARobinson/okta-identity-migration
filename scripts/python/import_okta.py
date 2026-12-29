"""Step 3: Import the plan into Okta (groups, users, memberships).

Safe by default: without --apply it only prints what it WOULD do.
It is idempotent: users and groups that already exist are matched, not duplicated,
so you can re-run it after fixing an error.

Users are created STAGED (activate=false) unless migration_rules.json says
otherwise. Staged users cannot sign in yet. Activation happens at cutover
with activate_users.py, so nobody gets an email before go-live.

Usage:
    python scripts/python/import_okta.py              # dry run
    python scripts/python/import_okta.py --apply      # make the changes

Writes:
    out/import_log.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

from common import (
    add_common_args,
    init,
    CONFIG_DIR,
    DEFAULT_OUT,
    ApiError,
    OktaClient,
    load_json,
    log,
    read_csv,
    write_csv,
)

LOG_FIELDS = ["object", "name", "action", "result", "id", "detail"]


def run(plan_dir: Path, apply: bool, activate: bool) -> list[dict]:
    users = read_csv(plan_dir / "okta_users.csv")
    groups = read_csv(plan_dir / "okta_groups.csv")
    memberships = read_csv(plan_dir / "okta_memberships.csv")
    results: list[dict] = []

    if not apply:
        for g in groups:
            results.append({"object": "group", "name": g["name"], "action": "create", "result": "dry-run"})
        for u in users:
            results.append({"object": "user", "name": u["login"], "action": "create staged" if not activate else "create active", "result": "dry-run"})
        for m in memberships:
            results.append({"object": "membership", "name": f"{m['login']} -> {m['group']}", "action": "add", "result": "dry-run"})
        return results

    okta = OktaClient.from_env()

    group_ids: dict[str, str] = {}
    for g in groups:
        try:
            existing = okta.find_group(g["name"])
            if existing:
                group_ids[g["name"]] = existing["id"]
                results.append({"object": "group", "name": g["name"], "action": "match", "result": "exists", "id": existing["id"]})
            else:
                created = okta.create_group(g["name"], g["description"])
                group_ids[g["name"]] = created["id"]
                results.append({"object": "group", "name": g["name"], "action": "create", "result": "ok", "id": created["id"]})
        except ApiError as err:
            results.append({"object": "group", "name": g["name"], "action": "create", "result": "error", "detail": str(err)})

    user_ids: dict[str, str] = {}
    for u in users:
        profile = {k: v for k, v in u.items() if v}
        try:
            existing = okta.get_user(u["login"])
            if existing:
                user_ids[u["login"].lower()] = existing["id"]
                okta.update_user(existing["id"], profile)
                results.append({"object": "user", "name": u["login"], "action": "update", "result": "ok", "id": existing["id"], "detail": existing.get("status", "")})
            else:
                created = okta.create_user(profile, [], activate)
                user_ids[u["login"].lower()] = created["id"]
                results.append({"object": "user", "name": u["login"], "action": "create", "result": "ok", "id": created["id"], "detail": created.get("status", "")})
        except ApiError as err:
            results.append({"object": "user", "name": u["login"], "action": "create", "result": "error", "detail": str(err)})

    for m in memberships:
        gid, uid = group_ids.get(m["group"]), user_ids.get(m["login"].lower())
        name = f"{m['login']} -> {m['group']}"
        if not gid or not uid:
            results.append({"object": "membership", "name": name, "action": "add", "result": "skipped", "detail": "group or user missing"})
            continue
        try:
            okta.add_to_group(gid, uid)  # PUT is idempotent
            results.append({"object": "membership", "name": name, "action": "add", "result": "ok"})
        except ApiError as err:
            results.append({"object": "membership", "name": name, "action": "add", "result": "error", "detail": str(err)})

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--apply", action="store_true", help="actually write to Okta")
    add_common_args(parser)
    args = parser.parse_args()
    init(args)

    rules = load_json(CONFIG_DIR / "migration_rules.json")
    results = run(Path(args.plan_dir), args.apply, bool(rules.get("activate_on_import")))
    # A dry run never overwrites the log of a real import, because rollback reads it
    log_name = "import_log.csv" if args.apply else "import_dryrun_log.csv"
    write_csv(Path(args.plan_dir) / log_name, results, LOG_FIELDS)

    errors = [r for r in results if r["result"] == "error"]
    mode = "APPLIED" if args.apply else "DRY RUN (nothing changed, add --apply to run)"
    log.info("%s: %d actions, %d errors. See out/%s", mode, len(results), len(errors), log_name)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
