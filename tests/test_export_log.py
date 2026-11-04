"""tools/export_log.py: the force-redact list. Synthetic words only."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import export_log as E  # noqa: E402


class ForceRedact(unittest.TestCase):
    def _red(self, force_lines):
        red = E.Redactor()
        red._name("Dawn Quoll", split=True)     # "dawn" is common and only warned about
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".force-redact"
            p.write_text("\n".join(force_lines), encoding="utf-8")
            red.load_forced(p)
        return red.finish()

    def _run(self, red, text):
        stats = {"count": 0, "warn": [], "skipped": {}, "notes": [], "tools": 0}
        return red.redact(text, "t", stats), stats

    def test_common_word_kept_without_list(self):
        out, stats = self._run(self._red([]), "Dawn is here, ask Quoll")
        self.assertEqual(out, "Dawn is here, ask [redacted]")
        self.assertEqual(stats["skipped"], {"dawn": 1})

    def test_forced_word_redacted_and_not_warned(self):
        out, stats = self._run(self._red(["# names that are also common words", "DAWN  # also a time of day"]),
                               "Dawn is here, ask Quoll")
        self.assertEqual(out, "[redacted] is here, ask [redacted]")
        self.assertEqual(stats["skipped"], {})

    def test_missing_file_is_fine(self):
        red = E.Redactor().load_forced(Path(os.devnull) / "nope")
        self.assertEqual(red.forced, set())


if __name__ == "__main__":
    unittest.main()
