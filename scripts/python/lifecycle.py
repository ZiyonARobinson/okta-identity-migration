"""Cutover and joiner / mover / leaver (JML) actions in Okta.

All commands are dry runs unless you add --apply.

    # Cutover: activate STAGED users from the plan and send the activation email
    python scripts/python/lifecycle.py cutover --apply
    # Pilot: only one department, capped (the free Okta org allows 10 active users)
    python scripts/python/lifecycle.py cutover --department IT --max 5 --apply
    # Quiet pilot: activate without the email (the activation link stays in Okta)
    python scripts/python/lifecycle.py cutover --department IT --max 5 --no-email --apply

    # Joiner: create and activate one new hire, add department + all-staff groups
    python scripts/python/lifecycle.py joiner --login ava.patel@example.com --first Ava \
        --last Patel --department Finance --title "AP Specialist" --apply

    # Mover: change department, swap department group, keep everything else
    python scripts/python/lifecycle.py mover --login brian.cho@example.com --department Sales --apply

    # Leaver: kill sessions, suspend now, deactivate (use --deactivate for final offboarding)
    python scripts/python/lifecycle.py leaver --login ethan.walsh@example.com --deactivate --apply

Every action is appended to out/lifecycle_audit.csv (who, what, when) as an audit trail.
"""

from __future__ import annotations

import argparse
import csv
import getpass
from datetime import datetime, timezone
from pathlib import Path

from common import CONFIG_DIR, DEFAULT_OUT, OktaClient, add_common_args, init, load_json, log, read_csv

AUDIT = DEFAULT_OUT / "lifecycle_audit.csv"


def dept_group(department: str) -> str:
    g = load_json(CONFIG_DIR / "migration_rules.json").get("groups", {})
    return f"{g.get('rename_prefix_to', '')}{department}"


def all_staff_group() -> str:
    return dept_group("All-Staff")


def audit(action: str, login: str, detail: str, applied: bool) -> None:
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    new = not AUDIT.exists()
    with AUDIT.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["timestamp_utc", "operator", "action", "login", "detail", "applied"])
        w.writerow([datetime.now(timezone.utc).isoformat(timespec="seconds"), getpass.getuser(), action, login, detail, applied])


def cmd_cutover(args, okta: OktaClient | None) -> None:
    planned = read_csv(Path(args.plan_dir) / "okta_users.csv")
    if args.department:
        planned = [p for p in planned if p.get("department", "").lower() == args.department.lower()]
    if args.max:
        planned = planned[: args.max]
    send = not args.no_email
    how = "and send activation email" if send else "without email (activation link stays in Okta)"
    for p in planned:
        if not okta:
            log.info("[dry-run] would activate %s %s", p["login"], how)
            continue
        user = okta.get_user(p["login"])
        if user and user.get("status") == "STAGED":
            okta.lifecycle(user["id"], "activate", send_email=send)
            log.info("activated %s %s", p["login"], how)
        audit("cutover-activate", p["login"], (user or {}).get("status", "missing"), True)


def cmd_joiner(args, okta: OktaClient | None) -> None:
    profile = {
        "login": args.login, "email": args.email or args.login,
        "firstName": args.first, "lastName": args.last,
        "department": args.department, "title": args.title or "",
    }
    groups = [all_staff_group(), dept_group(args.department)]
    if not okta:
        log.info("[dry-run] would create %s, activate, add to %s", args.login, groups)
        audit("joiner", args.login, ";".join(groups), False)
        return
    gids = [g["id"] for g in (okta.find_group(n) for n in groups) if g]
    if args.no_email:
        # Create staged, then activate without the welcome email
        user = okta.create_user({k: v for k, v in profile.items() if v}, gids, activate=False)
        okta.lifecycle(user["id"], "activate", send_email=False)
    else:
        user = okta.create_user({k: v for k, v in profile.items() if v}, gids, activate=True)
    log.info("created %s in %d groups%s", args.login, len(gids), " (no email)" if args.no_email else "")
    audit("joiner", args.login, ";".join(groups), True)


def cmd_mover(args, okta: OktaClient | None) -> None:
    if not okta:
        log.info("[dry-run] would set department=%s and move %s into %s", args.department, args.login, dept_group(args.department))
        audit("mover", args.login, f"department -> {args.department}", False)
        return
    user = okta.get_user(args.login)
    if not user:
        raise SystemExit(f"{args.login} not found in Okta")
    old_dept = user["profile"].get("department", "")
    changes = {"department": args.department}
    if args.title:
        changes["title"] = args.title
    okta.update_user(user["id"], changes)
    old_g, new_g = okta.find_group(dept_group(old_dept)), okta.find_group(dept_group(args.department))
    if old_g:
        okta.remove_from_group(old_g["id"], user["id"])
    if new_g:
        okta.add_to_group(new_g["id"], user["id"])
    log.info("moved %s from %s to %s", args.login, old_dept, args.department)
    audit("mover", args.login, f"{old_dept} -> {args.department}", True)


def cmd_leaver(args, okta: OktaClient | None) -> None:
    step = "suspend + clear sessions" + (" + deactivate" if args.deactivate else "")
    if not okta:
        log.info("[dry-run] would %s for %s", step, args.login)
        audit("leaver", args.login, step, False)
        return
    user = okta.get_user(args.login)
    if not user:
        raise SystemExit(f"{args.login} not found in Okta")
    okta.clear_sessions(user["id"])  # sign them out everywhere first
    if args.deactivate:
        okta.lifecycle(user["id"], "deactivate")
    elif user.get("status") == "ACTIVE":
        okta.lifecycle(user["id"], "suspend")
    log.info("%s done for %s", step, args.login)
    audit("leaver", args.login, step, True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan-dir", default=str(DEFAULT_OUT))
    add_common_args(parser)
    sub = parser.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("cutover")
    c.add_argument("--department", help="only activate this department (pilot)")
    c.add_argument("--max", type=int, help="activate at most N users (free Okta orgs cap active users)")
    c.add_argument("--no-email", action="store_true", help="activate without sending the activation email (lab or quiet pilot)")
    c.add_argument("--apply", action="store_true")

    j = sub.add_parser("joiner")
    j.add_argument("--login", required=True)
    j.add_argument("--email")
    j.add_argument("--first", required=True)
    j.add_argument("--last", required=True)
    j.add_argument("--department", required=True)
    j.add_argument("--title")
    j.add_argument("--no-email", action="store_true", help="activate without the welcome email")
    j.add_argument("--apply", action="store_true")

    m = sub.add_parser("mover")
    m.add_argument("--login", required=True)
    m.add_argument("--department", required=True)
    m.add_argument("--title")
    m.add_argument("--apply", action="store_true")

    lv = sub.add_parser("leaver")
    lv.add_argument("--login", required=True)
    lv.add_argument("--deactivate", action="store_true", help="final offboarding (default is suspend)")
    lv.add_argument("--apply", action="store_true")

    args = parser.parse_args()
    init(args)
    okta = OktaClient.from_env() if args.apply else None
    {"cutover": cmd_cutover, "joiner": cmd_joiner, "mover": cmd_mover, "leaver": cmd_leaver}[args.cmd](args, okta)


if __name__ == "__main__":
    main()
