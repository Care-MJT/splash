"""Offline controls using the eight original logs. No GPU calls."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import reproduce as r

SAVED = Path(__file__).resolve().parent / "evidence"


class Audit(unittest.TestCase):
    def test_original(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(r.audit(SAVED), [0, 0, 28, 1, 33, 8, 0, 0])

    def test_incomplete_is_never_green(self):
        green = (SAVED / "upstream-matrix-plain.log").read_text()
        red = (SAVED / "upstream-matrix-validated.log").read_text()
        for mode, raw, code in (
            ("plain", green, 1),
            ("plain", r.BANNER + "\n" + green, 0),
            ("validated", green, 0),
            ("plain", green.splitlines()[-1], 0),
            ("plain", "skipped\n" + green, 0),
            ("plain", green + green, 0),
            ("plain", "  FAIL bad\n" + green, 0),
            (
                "validated",
                red.replace("gguf-projection: FAIL (28", "gguf-projection: FAIL (29"),
                1,
            ),
            ("validated", red, 0),
            ("validated", red.replace(r.BANNER, ""), 1),
            ("validated", red, -9),
            ("validated", red + "incomplete\n", 1),
        ):
            with self.subTest(mode=mode, code=code), self.assertRaises(ValueError):
                r.parse("matrix", mode, raw, code)

    def test_replay(self):
        # Only the projector subprocess and host metadata are replaced. Check mode,
        # filtering, case order, failure propagation and output handling.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            src = root / "src"
            tests = src / "build/engine-tests"
            tests.mkdir(parents=True)
            for file in ("gguf-projection", "production-and-test.metallib"):
                (tests / file).write_bytes(b"test")
            runs = list(r.schedule())

            def command(argv, **kw):
                section, mode, key = runs.pop(0)
                env = kw["env"]
                self.assertEqual(env["GGUF_PROJECTION_ONLY"], section)
                self.assertEqual(env["SPLASH_TEST_FORMATS"], r.FILTERS[section])
                expected = (
                    {"MTL_SHADER_VALIDATION": "1"}
                    if mode.startswith("validated")
                    else {}
                )
                self.assertEqual(
                    {k: v for k, v in env.items() if k.startswith("MTL_")}, expected
                )
                kw["stdout"].write((SAVED / (key + ".log")).read_bytes())
                return r.subprocess.CompletedProcess(argv, int(bool(expected)))

            def metadata(*argv):
                return r.BASE if "rev-parse" in argv else ""

            with (
                patch.dict(
                    r.os.environ,
                    {
                        "MTL_SHADER_VALIDATION_GLOBAL_MEMORY": "0",
                        "MTL_SHADER_VALIDATION": "1",
                    },
                ),
                patch.object(r, "output", metadata),
                patch.object(r.subprocess, "check_output", return_value=b""),
                patch.object(r.subprocess, "run", command),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(r.run(src, root / "record", 1), 1)
            self.assertEqual(runs, [])


if __name__ == "__main__":
    unittest.main()
