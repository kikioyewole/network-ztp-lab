import json
import pathlib
import tempfile
import unittest
from unittest import mock

import audit_log


class ConfigHash(unittest.TestCase):
    def test_ignores_comments_headers_blanks_and_trailing_spaces(self):
        a = "Building configuration...\nCurrent configuration : 10 bytes\n!\nhostname x \n\n"
        b = "hostname x\n! changed comment\nCurrent configuration : 99 bytes\n"
        self.assertEqual(audit_log.config_hash(a), audit_log.config_hash(b))

    def test_a_real_change_changes_the_hash(self):
        self.assertNotEqual(audit_log.config_hash("hostname x\n"),
                            audit_log.config_hash("hostname y\n"))


class Writer(unittest.TestCase):
    def test_rotation_keeps_a_fixed_number_of_owner_only_files(self):
        path = pathlib.Path(tempfile.mkdtemp()) / "a.jsonl"
        for n in range(6):
            audit_log.append(path, {"n": n}, max_bytes=5, keep=2)
        names = sorted(p.name for p in path.parent.iterdir())
        self.assertEqual(names, ["a.jsonl", "a.jsonl.1", "a.jsonl.2"])
        for p in path.parent.iterdir():
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)

    def test_record_holds_hashes_only(self):
        path = pathlib.Path(tempfile.mkdtemp()) / "c.jsonl"
        audit_log.record_config(path, "sw", "deploy", "tacacs-server key SECRETWORD\n",
                                "x\n", "y\n", True)
        text = path.read_text()
        self.assertNotIn("SECRETWORD", text)
        record = json.loads(text)
        self.assertEqual(len(record["before_sha256"]), 64)
        self.assertTrue(record["verified"])

    def test_nothing_is_written_under_unit_tests(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        with mock.patch.object(audit_log, "AUDIT_DIR", tmp / "audit"):
            self.assertIsNone(audit_log.audit_config("sw", "deploy", "a", "b", "c", True))
        self.assertFalse((tmp / "audit").exists())


if __name__ == "__main__":
    unittest.main()
