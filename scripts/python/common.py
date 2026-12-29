"""Shared helpers for the Entra ID to Okta migration scripts.

Standard library only, so the scripts run on any machine with Python 3.9+
without installing packages.

Secrets are never hard-coded. Everything sensitive is read from environment
variables (or a local .env file that is ignored by git).
"""

from __future__ import annotations

import csv
import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO_ROOT / "out"
SAMPLE_DIR = REPO_ROOT / "sample-data"
CONFIG_DIR = REPO_ROOT / "config"

log = logging.getLogger("migration")


def setup_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from .env into os.environ (without overriding)."""
    env_file = path or (REPO_ROOT / ".env")
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def add_common_args(parser) -> None:
    """Flags every script shares."""
    parser.add_argument(
        "--env-file",
        help="env file to load (default .env). Use one per client tenant, e.g. .env.clientA",
    )
    parser.add_argument("-v", "--verbose", action="store_true")


def init(args) -> None:
    """Set up logging and load the chosen env file."""
    setup_logging(getattr(args, "verbose", False))
    env_file = getattr(args, "env_file", None)
    if env_file:
        path = Path(env_file)
        if not path.is_absolute():
            path = REPO_ROOT / path
        if not path.exists():
            raise SystemExit(f"env file not found: {path}")
        load_dotenv(path)
    else:
        load_dotenv()


def require_env(*names: str) -> dict[str, str]:
    """Return the named environment variables or exit with a clear message."""
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        raise SystemExit(
            "Missing environment variables: "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill them in."
        )
    return {n: os.environ[n] for n in names}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return [dict(row) for row in csv.DictReader(fh)]


def write_csv(path: Path, rows: Iterable[dict[str, Any]], fieldnames: list[str]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


class ApiError(RuntimeError):
    def __init__(self, status: int, body: str, url: str):
        super().__init__(f"HTTP {status} from {url}: {body[:300]}")
        self.status = status
        self.body = body
        self.url = url


def http_json(
    method: str,
    url: str,
    headers: dict[str, str] | None = None,
    body: Any = None,
    form: dict[str, str] | None = None,
    max_retries: int = 5,
) -> tuple[int, Any, dict[str, str]]:
    """Small JSON HTTP client with retry on 429 and 5xx.

    Okta returns X-Rate-Limit-Reset (epoch seconds) on 429; Microsoft Graph
    returns Retry-After (seconds). Both are honored.
    """
    hdrs = {"Accept": "application/json", **(headers or {})}
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"

    for attempt in range(1, max_retries + 1):
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode() or "null"
                return resp.status, json.loads(raw), dict(resp.headers)
        except urllib.error.HTTPError as err:
            text = err.read().decode(errors="replace")
            if err.code in (429, 500, 502, 503, 504) and attempt < max_retries:
                wait = _retry_wait(err.headers, attempt)
                log.warning("HTTP %s on %s, retrying in %ss", err.code, url, wait)
                time.sleep(wait)
                continue
            raise ApiError(err.code, text, url) from None
    raise RuntimeError("unreachable")


def _retry_wait(headers: Any, attempt: int) -> int:
    reset = headers.get("X-Rate-Limit-Reset") if headers else None
    if reset and reset.isdigit():
        return max(1, int(reset) - int(time.time()) + 1)
    retry_after = headers.get("Retry-After") if headers else None
    if retry_after and retry_after.isdigit():
        return int(retry_after)
    return min(30, 2 ** attempt)


def next_link(headers: dict[str, str]) -> str | None:
    """Parse Okta's Link header and return the rel="next" URL if present."""
    link = headers.get("Link") or headers.get("link") or ""
    for part in link.split(","):
        if 'rel="next"' in part:
            return part[part.find("<") + 1 : part.find(">")]
    return None


class OktaClient:
    """Thin wrapper over the Okta Management API (Users, Groups)."""

    def __init__(self, org_url: str, api_token: str):
        self.base = org_url.rstrip("/") + "/api/v1"
        self.headers = {"Authorization": f"SSWS {api_token}"}

    @classmethod
    def from_env(cls) -> "OktaClient":
        env = require_env("OKTA_ORG_URL", "OKTA_API_TOKEN")
        return cls(env["OKTA_ORG_URL"], env["OKTA_API_TOKEN"])

    def _call(self, method: str, path: str, body: Any = None) -> Any:
        _, data, _ = http_json(method, self.base + path, self.headers, body=body)
        return data

    # Users
    def get_user(self, login: str) -> dict | None:
        try:
            return self._call("GET", "/users/" + urllib.parse.quote(login, safe=""))
        except ApiError as err:
            if err.status == 404:
                return None
            raise

    def create_user(self, profile: dict, group_ids: list[str], activate: bool) -> dict:
        qs = "?activate=" + ("true" if activate else "false")
        return self._call("POST", "/users" + qs, {"profile": profile, "groupIds": group_ids})

    def update_user(self, user_id: str, profile: dict) -> dict:
        # POST = partial update (only the attributes sent are changed)
        return self._call("POST", f"/users/{user_id}", {"profile": profile})

    def lifecycle(self, user_id: str, action: str, send_email: bool = False) -> Any:
        # action: activate | deactivate | suspend | unsuspend
        suffix = ""
        if action in ("activate", "deactivate"):
            suffix = "?sendEmail=" + ("true" if send_email else "false")
        return self._call("POST", f"/users/{user_id}/lifecycle/{action}{suffix}")

    def clear_sessions(self, user_id: str) -> Any:
        return self._call("DELETE", f"/users/{user_id}/sessions")

    def user_groups(self, user_id: str) -> list[dict]:
        return self._call("GET", f"/users/{user_id}/groups") or []

    # Groups
    def find_group(self, name: str) -> dict | None:
        q = urllib.parse.quote(name)
        for grp in self._call("GET", f"/groups?q={q}&limit=50") or []:
            if grp.get("profile", {}).get("name") == name:
                return grp
        return None

    def create_group(self, name: str, description: str) -> dict:
        return self._call("POST", "/groups", {"profile": {"name": name, "description": description}})

    def add_to_group(self, group_id: str, user_id: str) -> None:
        self._call("PUT", f"/groups/{group_id}/users/{user_id}")

    def remove_from_group(self, group_id: str, user_id: str) -> None:
        self._call("DELETE", f"/groups/{group_id}/users/{user_id}")

    # Rollback
    def get_user_by_id(self, user_id: str) -> dict | None:
        try:
            return self._call("GET", f"/users/{user_id}")
        except ApiError as err:
            if err.status == 404:
                return None
            raise

    def delete_user(self, user_id: str) -> None:
        # Okta needs a user DEPROVISIONED before delete: first DELETE deactivates, second deletes
        user = self.get_user_by_id(user_id)
        if not user:
            return
        if user.get("status") != "DEPROVISIONED":
            self._call("DELETE", f"/users/{user_id}?sendEmail=false")
        self._call("DELETE", f"/users/{user_id}?sendEmail=false")

    def delete_group(self, group_id: str) -> None:
        self._call("DELETE", f"/groups/{group_id}")
