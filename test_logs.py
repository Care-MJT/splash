"""Check the test reader with good and damaged logs. No GPU needed."""

import unittest
from pathlib import Path

from test_nano import passed

ROOT = Path(__file__).resolve().parent / "evidence"


def capture(name):
    # The original MacBook shell timed the process. The test runner reads only its output.
    return (ROOT / (name + ".log")).read_text().partition("\n\nreal\t")[0]


class TestLogs(unittest.TestCase):
    def test_captures(self):
        for name, stem in (
            ("index", "m5-validated-index-only"),
            ("token", "combined-token-test-validated"),
            ("focused", "combined-draft-test-validated"),
            ("strict", "strict"),
        ):
            data = capture(stem)
            with self.subTest(name=name):
                self.assertTrue(passed(name, data, True))
                self.assertFalse(passed(name, data, False))
                self.assertFalse(passed(name, "skipped 1\n" + data, True))
                self.assertFalse(passed(name, "validation error\n" + data, True))
                self.assertFalse(passed(name, data.replace("PASS", "FAIL"), True))
                self.assertFalse(passed(name, data.split("PASS")[0], True))

    def test_duplicate_and_missing_row(self):
        data = capture("combined-token-test-plain")
        self.assertTrue(passed("token", data, False))
        self.assertFalse(passed("token", data.replace("projection PASS\n", ""), False))
        duplicate = data.replace("projection PASS", "Table16 PASS")
        self.assertFalse(passed("token", duplicate, False))


if __name__ == "__main__":
    unittest.main()
