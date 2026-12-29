"""Step 2: Transform the Entra ID export into an Okta import plan.

Runs fully offline. Nothing is sent anywhere. It applies the attribute map
and the migration rules, then writes:

    out/okta_users.csv        users that will be created in Okta
    out/okta_groups.csv       groups that will be created in Okta
    out/okta_memberships.csv  group memberships to add
    out/excluded.csv          accounts left out, with the reason (review this!)
    out/transform_summary.json

Usage:
    python scripts/python/transform.py
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from common import CONFIG_DIR, DEFAULT_OUT, add_common_args, init, load_json, log, read_csv, write_csv

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def rewrite_domain(value: str, rules: dict) -> str:
    rw = rules.get("login_domain_rewrite") or {}
    src, dst = rw.get("from"), rw.get("to")
    if value and src and dst and value.lower().endswith("@" + src.lower()):
        return value[: -len(src)] + dst
    return value


def exclusion_reason(user: dict, rules: dict) -> str | None:
    ex = rules.get("exclude", {})
    upn = user.get("userPrincipalName", "").lower()
    if ex.get("guest_accounts") and (user.get("userType") == "Guest" or "#ext#" in upn):
        return "guest account (B2B partner, handled outside workforce migration)"
    for prefix in ex.get("upn_prefixes", []):
        if upn.startswith(prefix.lower()):
            return f"non-human or emergency account (UPN starts with '{prefix}')"
    if ex.get("disabled_accounts") and str(user.get("accountEnabled")).lower() != "true":
        return "disabled in Entra ID (leaver, do not migrate)"
    return None


def parse_ts(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def stale_cutoff(users: list[dict], rules: dict, as_of: str | None) -> datetime | None:
    """Inactivity is measured from --as-of, or from the newest sign-in in the export.

    Using the export's own newest sign-in keeps results the same no matter when
    an old export is re-run.
    """
    days = (rules.get("stale_accounts") or {}).get("days")
    if not days:
        return None
    ref = parse_ts(as_of) if as_of else max(filter(None, (parse_ts(u.get("lastSignInDateTime", "")) for u in users)), default=None)
    return ref - timedelta(days=int(days)) if ref else None


def map_user(user: dict, attr_map: dict, rules: dict) -> dict:
    profile = {}
    for okta_attr, entra_attr in attr_map.items():
        if okta_attr.startswith("_"):
            continue
        profile[okta_attr] = (user.get(entra_attr) or "").strip()
    if not profile.get("email") and rules.get("email_fallback_to_upn"):
        profile["email"] = profile.get("login", "")
    profile["login"] = rewrite_domain(profile.get("login", ""), rules)
    profile["email"] = rewrite_domain(profile.get("email", ""), rules)
    if profile.get("manager"):
        profile["manager"] = rewrite_domain(profile["manager"], rules)
    profile["email"] = lab_email(profile["email"], rules.get("lab_email_mailbox", ""))
    return profile


def lab_email(email: str, mailbox: str) -> str:
    """Free Okta orgs only accept emails on the org creator's domain.

    With a lab mailbox set (for example you@gmail.com), each user gets a
    plus-address on it: dana.whitfield@corp.com -> you+dana.whitfield@gmail.com.
    The login stays the real UPN. Leave the mailbox empty for a paid org.
    """
    if not mailbox or "@" not in mailbox or "@" not in email:
        return email
    box, domain = mailbox.strip().split("@", 1)
    tag = re.sub(r"[^A-Za-z0-9._-]", "-", email.split("@", 1)[0])
    return f"{box}+{tag}@{domain}"


def okta_group_name(name: str, rules: dict) -> str:
    g = rules.get("groups", {})
    src, dst = g.get("rename_prefix_from"), g.get("rename_prefix_to")
    if src and dst is not None and name.startswith(src):
        return dst + name[len(src):]
    return name


def transform(export_dir: Path, out_dir: Path, attr_map: dict, rules: dict, as_of: str | None = None) -> dict:
    users = read_csv(export_dir / "entra_users.csv")
    groups = read_csv(export_dir / "entra_groups.csv")
    members = read_csv(export_dir / "entra_group_members.csv")

    planned, excluded = [], []
    seen_login, seen_email = {}, {}
    upn_to_login = {}
    required = rules.get("required_attributes", [])
    cutoff = stale_cutoff(users, rules, as_of)
    stale_days = (rules.get("stale_accounts") or {}).get("days")

    for u in users:
        upn = u.get("userPrincipalName", "")
        reason = exclusion_reason(u, rules)
        if reason:
            excluded.append({"userPrincipalName": upn, "reason": reason})
            continue
        last = parse_ts(u.get("lastSignInDateTime", ""))
        if cutoff and last and last < cutoff:
            excluded.append({"userPrincipalName": upn, "reason": f"stale: no sign-in for {stale_days}+ days, last {last.date()} (hold until the manager confirms)"})
            continue
        profile = map_user(u, attr_map, rules)
        missing = [a for a in required if not profile.get(a)]
        if missing:
            excluded.append({"userPrincipalName": upn, "reason": "missing required: " + ", ".join(missing) + " (fix in Entra, re-export)"})
            continue
        if not EMAIL_RE.match(profile["email"]):
            excluded.append({"userPrincipalName": upn, "reason": f"invalid email '{profile['email']}'"})
            continue
        login_key, email_key = profile["login"].lower(), profile["email"].lower()
        if login_key in seen_login:
            excluded.append({"userPrincipalName": upn, "reason": f"duplicate login with {seen_login[login_key]}"})
            continue
        if email_key in seen_email:
            excluded.append({"userPrincipalName": upn, "reason": f"duplicate email with {seen_email[email_key]} (likely an old or alias account)"})
            continue
        seen_login[login_key] = upn
        seen_email[email_key] = upn
        upn_to_login[upn.lower()] = profile["login"]
        planned.append(profile)

    # Manager must also be migrating, otherwise blank it so Okta does not hold a dangling reference
    planned_logins = {p["login"].lower() for p in planned}
    for p in planned:
        if p.get("manager") and p["manager"].lower() not in planned_logins:
            p["manager"] = ""

    g_rules = rules.get("groups", {})
    skip = set(g_rules.get("skip", []))
    planned_groups, skipped_groups = [], []
    group_map = {}
    for g in groups:
        name = g["displayName"]
        if name in skip:
            skipped_groups.append({"group": name, "reason": "privileged group, rebuild by hand with least privilege"})
            continue
        if g_rules.get("security_groups_only") and str(g.get("securityEnabled")).lower() != "true":
            skipped_groups.append({"group": name, "reason": "not a security group (Microsoft 365 / distribution group stays in M365)"})
            continue
        okta_name = okta_group_name(name, rules)
        group_map[name] = okta_name
        planned_groups.append({"name": okta_name, "description": (g.get("description") or "") + f" (migrated from Entra group {name})", "sourceGroup": name})

    memberships = []
    for m in members:
        okta_group = group_map.get(m["groupDisplayName"])
        login = upn_to_login.get(m["userPrincipalName"].lower())
        if okta_group and login:
            memberships.append({"group": okta_group, "login": login})

    user_fields = [k for k in attr_map if not k.startswith("_")]
    write_csv(out_dir / "okta_users.csv", planned, user_fields)
    write_csv(out_dir / "okta_groups.csv", planned_groups, ["name", "description", "sourceGroup"])
    write_csv(out_dir / "okta_memberships.csv", memberships, ["group", "login"])
    write_csv(out_dir / "excluded.csv", excluded, ["userPrincipalName", "reason"])
    write_csv(out_dir / "skipped_groups.csv", skipped_groups, ["group", "reason"])

    summary = {
        "source_users": len(users),
        "users_to_migrate": len(planned),
        "users_excluded": len(excluded),
        "exclusion_reasons": dict(Counter(e["reason"].split(" (")[0].split(" with ")[0].split(":")[0] for e in excluded)),
        "source_groups": len(groups),
        "groups_to_migrate": len(planned_groups),
        "groups_skipped": len(skipped_groups),
        "memberships_to_add": len(memberships),
    }
    (out_dir / "transform_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--export-dir", default=str(DEFAULT_OUT), help="folder with the entra_*.csv files")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--as-of", help="date to measure inactivity from, e.g. 2026-12-29 (default: newest sign-in in the export)")
    parser.add_argument("--lab-mailbox", help="free Okta org only: give every user a plus-address on this mailbox, e.g. you@gmail.com")
    add_common_args(parser)
    args = parser.parse_args()
    init(args)

    attr_map = load_json(CONFIG_DIR / "attribute_map.json")
    rules = load_json(CONFIG_DIR / "migration_rules.json")
    if args.lab_mailbox:
        rules["lab_email_mailbox"] = args.lab_mailbox
    summary = transform(Path(args.export_dir), Path(args.out), attr_map, rules, args.as_of)
    log.info("Plan ready: %s", json.dumps(summary))
    log.info("Review out/excluded.csv before importing.")


if __name__ == "__main__":
    main()
