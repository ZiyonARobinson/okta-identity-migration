"""Unit tests for the transform step. Run: python -m unittest discover -s tests"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "python"))

from common import CONFIG_DIR, SAMPLE_DIR, load_json, read_csv  # noqa: E402
from transform import exclusion_reason, lab_email, okta_group_name, transform  # noqa: E402
from rollback import plan as rollback_plan  # noqa: E402
from report import build as build_report  # noqa: E402


class TransformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.rules = load_json(CONFIG_DIR / "migration_rules.json")
        cls.summary = transform(SAMPLE_DIR, cls.tmp, load_json(CONFIG_DIR / "attribute_map.json"), cls.rules)
        cls.users = read_csv(cls.tmp / "okta_users.csv")
        cls.excluded = {r["userPrincipalName"]: r["reason"] for r in read_csv(cls.tmp / "excluded.csv")}

    def test_counts_balance(self):
        s = self.summary
        self.assertEqual(s["source_users"], s["users_to_migrate"] + s["users_excluded"])

    def test_guests_and_breakglass_excluded(self):
        self.assertTrue(any("guest" in r for r in self.excluded.values()))
        self.assertIn("breakglass01@bluebonnetlogistics.example", self.excluded)
        self.assertIn("svc-scanner@bluebonnetlogistics.example", self.excluded)

    def test_disabled_user_excluded(self):
        self.assertIn("disabled", self.excluded["rachel.stone@bluebonnetlogistics.example"])

    def test_duplicate_email_caught(self):
        self.assertIn("duplicate email", self.excluded["tbecker@bluebonnetlogistics.example"])

    def test_missing_mail_falls_back_to_upn(self):
        oliver = next(u for u in self.users if u["login"].startswith("oliver.grant"))
        self.assertEqual(oliver["email"], oliver["login"])

    def test_privileged_group_not_migrated(self):
        groups = [g["name"] for g in read_csv(self.tmp / "okta_groups.csv")]
        self.assertNotIn("OKTA-Entra-Global-Admins", groups)
        self.assertIn("OKTA-All-Staff", groups)

    def test_group_rename(self):
        self.assertEqual(okta_group_name("SG-Finance", self.rules), "OKTA-Finance")

    def test_stale_accounts_held(self):
        self.assertIn("stale", self.excluded["victor.osei@bluebonnetlogistics.example"])
        self.assertIn("stale", self.excluded["fatima.haddad@bluebonnetlogistics.example"])

    def test_stale_check_can_be_turned_off(self):
        rules = {**self.rules, "stale_accounts": {"days": 0}}
        out = Path(tempfile.mkdtemp())
        summary = transform(SAMPLE_DIR, out, load_json(CONFIG_DIR / "attribute_map.json"), rules)
        self.assertEqual(summary["users_to_migrate"], self.summary["users_to_migrate"] + 2)

    def test_report_accounts_for_everyone(self):
        text = build_report(self.tmp, "Test Co")
        self.assertIn("Every account is accounted for: **yes**", text)
        for upn in self.excluded:
            self.assertIn(upn, text)

    def test_rollback_only_touches_what_import_created(self):
        log = [
            {"object": "user", "name": "a@x.example", "action": "create", "result": "ok", "id": "u1"},
            {"object": "user", "name": "b@x.example", "action": "update", "result": "ok", "id": "u2"},
            {"object": "group", "name": "OKTA-IT", "action": "create", "result": "ok", "id": "g1"},
            {"object": "group", "name": "OKTA-HR", "action": "match", "result": "exists", "id": "g2"},
        ]
        users, groups = rollback_plan(log)
        self.assertEqual([u["id"] for u in users], ["u1"])
        self.assertEqual([g["id"] for g in groups], ["g1"])

    def test_lab_email_plus_address(self):
        self.assertEqual(lab_email("dana.whitfield@corp.example", "me@gmail.com"), "me+dana.whitfield@gmail.com")
        self.assertEqual(lab_email("dana.whitfield@corp.example", ""), "dana.whitfield@corp.example")

    def test_exclusion_rule_guest_by_upn(self):
        self.assertIsNotNone(exclusion_reason({"userPrincipalName": "x#EXT#@t.example", "userType": "Member", "accountEnabled": "true"}, self.rules))


if __name__ == "__main__":
    unittest.main()
