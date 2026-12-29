"""Unit tests for the transform step. Run: python -m unittest discover -s tests"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "python"))

from common import CONFIG_DIR, SAMPLE_DIR, load_json, read_csv  # noqa: E402
from transform import exclusion_reason, okta_group_name, transform  # noqa: E402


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

    def test_exclusion_rule_guest_by_upn(self):
        self.assertIsNotNone(exclusion_reason({"userPrincipalName": "x#EXT#@t.example", "userType": "Member", "accountEnabled": "true"}, self.rules))


if __name__ == "__main__":
    unittest.main()
