import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import generate
import validate as validator

NAME = "lab-access-sw01"
BLOCK = "archive\n path flash:rollback-\n!\n"


class ArchiveRule(unittest.TestCase):
    def setUp(self):
        self.device, self.text = generate.render(NAME, "yaml")

    def run_validate(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "output"
            out.mkdir()
            (out / f"{self.device['hostname']}.cfg").write_text(text)
            buf = io.StringIO()
            with mock.patch.object(validator, "ROOT", Path(tmp)), \
                    mock.patch.object(validator, "load_device",
                                      return_value=self.device), \
                    redirect_stdout(buf):
                ok = validator.validate(NAME)
        return ok, buf.getvalue()

    def test_the_template_carries_the_archive_block(self):
        lines = self.text.splitlines()
        self.assertEqual(lines[lines.index("archive") + 1], " path flash:rollback-")

    def test_a_config_with_the_block_passes(self):
        ok, out = self.run_validate(self.text)
        self.assertTrue(ok, out)

    def test_a_config_without_the_block_fails(self):
        ok, out = self.run_validate(self.text.replace(BLOCK, ""))
        self.assertFalse(ok)
        self.assertIn("FAIL archive", out)


if __name__ == "__main__":
    unittest.main()
