"""Step 1: Export users, groups and group memberships from Microsoft Entra ID.

Uses Microsoft Graph with an app registration (client credentials flow).
App permissions needed (application, admin consented, read only):
    User.Read.All, Group.Read.All, GroupMember.Read.All
Optional, for the stale account check (--with-signin):
    AuditLog.Read.All, and the tenant needs Entra ID P1 or P2 (a trial works)

Usage:
    python scripts/python/export_entra.py            # live export from your tenant
    python scripts/python/export_entra.py --sample   # copy the fake sample data instead

Writes:
    out/entra_users.csv, out/entra_groups.csv, out/entra_group_members.csv
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from common import (
    add_common_args,
    init,
    DEFAULT_OUT,
    SAMPLE_DIR,
    http_json,
    log,
    require_env,
    write_csv,
)

GRAPH = "https://graph.microsoft.com/v1.0"

USER_FIELDS = [
    "id",
    "userPrincipalName",
    "mail",
    "givenName",
    "surname",
    "displayName",
    "jobTitle",
    "department",
    "employeeId",
    "mobilePhone",
    "officeLocation",
    "accountEnabled",
    "userType",
    "managerUpn",
    "lastSignInDateTime",
]
GROUP_FIELDS = ["id", "displayName", "description", "securityEnabled", "mailEnabled"]
MEMBER_FIELDS = ["groupDisplayName", "userPrincipalName"]


def get_token(tenant: str, client_id: str, secret: str) -> str:
    url = f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
    _, data, _ = http_json(
        "POST",
        url,
        form={
            "client_id": client_id,
            "client_secret": secret,
            "scope": "https://graph.microsoft.com/.default",
            "grant_type": "client_credentials",
        },
    )
    return data["access_token"]


def graph_pages(url: str, token: str):
    headers = {"Authorization": f"Bearer {token}", "ConsistencyLevel": "eventual"}
    while url:
        _, data, _ = http_json("GET", url, headers)
        yield from data.get("value", [])
        url = data.get("@odata.nextLink")


def export_live(out_dir, with_signin: bool) -> None:
    env = require_env("ENTRA_TENANT_ID", "ENTRA_CLIENT_ID", "ENTRA_CLIENT_SECRET")
    token = get_token(env["ENTRA_TENANT_ID"], env["ENTRA_CLIENT_ID"], env["ENTRA_CLIENT_SECRET"])

    select = ",".join(f for f in USER_FIELDS if f not in ("managerUpn", "lastSignInDateTime"))
    if with_signin:
        select += ",signInActivity"
    users_url = (
        f"{GRAPH}/users?$select={select}"
        "&$expand=manager($select=userPrincipalName)&$top=100"
    )
    users = []
    for u in graph_pages(users_url, token):
        u["managerUpn"] = (u.get("manager") or {}).get("userPrincipalName", "")
        u["lastSignInDateTime"] = (u.get("signInActivity") or {}).get("lastSignInDateTime") or ""
        users.append(u)

    groups_url = f"{GRAPH}/groups?$select={','.join(GROUP_FIELDS)}&$top=100"
    groups = list(graph_pages(groups_url, token))

    members = []
    for g in groups:
        m_url = f"{GRAPH}/groups/{g['id']}/members/microsoft.graph.user?$select=userPrincipalName&$top=100"
        for m in graph_pages(m_url, token):
            members.append({"groupDisplayName": g["displayName"], "userPrincipalName": m["userPrincipalName"]})

    write_csv(out_dir / "entra_users.csv", users, USER_FIELDS)
    write_csv(out_dir / "entra_groups.csv", groups, GROUP_FIELDS)
    write_csv(out_dir / "entra_group_members.csv", members, MEMBER_FIELDS)
    log.info("Exported %d users, %d groups, %d memberships", len(users), len(groups), len(members))


def export_sample(out_dir) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ("entra_users.csv", "entra_groups.csv", "entra_group_members.csv"):
        shutil.copy(SAMPLE_DIR / name, out_dir / name)
    log.info("Copied fake sample export into %s", out_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sample", action="store_true", help="use the fake sample data, no tenant needed")
    parser.add_argument("--with-signin", action="store_true", help="include last sign-in (needs Entra P1 + AuditLog.Read.All)")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    add_common_args(parser)
    args = parser.parse_args()

    init(args)
    out_dir = Path(args.out)
    if args.sample:
        export_sample(out_dir)
    else:
        export_live(out_dir, args.with_signin)


if __name__ == "__main__":
    main()
