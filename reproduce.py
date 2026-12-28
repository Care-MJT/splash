"""Serial, weight-free control for the two Splash 1.9.3 projection failures."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

BASE = "0f6074d4fb75d46f692ba410fe993916ae7b6cec"
FILTERS = {"matrix": "q2k", "int8": "q4k"}
HEADINGS = {
    "matrix": "matrix decode: 1 of 55 formats, K 2048,",
    "int8": "int8 prefill: 2 of 15 formats,",
}
MODES = ("plain", "validated", "validated2", "plain2")
BANNER = "Metal GPU Validation Enabled"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def parse(section, mode, text, rc):
    lines = text.splitlines()
    valid = mode.startswith("validated")
    require(text.count(BANNER) == int(valid), "validation banner mismatch")
    require(
        not re.search(r"\bskip(?:s|ped)?\b", text, re.IGNORECASE), "skipped coverage"
    )
    main = [x for x in lines if x.startswith(HEADINGS[section])]
    require(len(main) == 1, "missing or duplicate filtered section")
    summaries = [x for x in lines if x.startswith("gguf-projection:")]
    require(len(summaries) == 1 and lines[-1] == summaries[0], "invalid final summary")
    if summaries[0] == "gguf-projection: PASS":
        require(
            rc == 0 and "FAIL" not in text and main[0].endswith(" ok"), "false pass"
        )
        return 0
    match = re.fullmatch(r"gguf-projection: FAIL \(([1-9]\d*) failures\)", summaries[0])
    require(rc == 1 and match and "  FAIL " in text, "aborted or unexpected result")
    counts = re.findall(
        r"^(?!gguf-projection:).* FAIL \((\d+) failures\)$", text, re.MULTILINE
    )
    require(sum(map(int, counts)) == int(match[1]), "inconsistent failure counts")
    return int(match[1])


def schedule():
    for mode in MODES:
        for section in FILTERS:
            yield section, mode, f"upstream-{section}-{mode}"


def audit(folder):
    saved = (folder / "status").read_text().splitlines()
    require(len(saved) == 8, "expected eight exit records")
    results = []
    for (section, mode, key), line in zip(schedule(), saved):
        name, code = line.split()
        require(name == key, "wrong case or order")
        n = parse(section, mode, (folder / (key + ".log")).read_text(), int(code))
        results.append(n)
        print(key, "failed comparisons", n)
    return results


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def run(source, folder, repeat):
    source = source.resolve()
    folder = folder.resolve()
    binary = source / "build/engine-tests/gguf-projection"
    library = binary.with_name("production-and-test.metallib")
    require(
        output("git", "-C", source, "rev-parse", "HEAD") == BASE, "wrong base commit"
    )
    diff = subprocess.check_output(
        ["git", "-C", source, "diff", "--binary", "HEAD", "--"]
    )
    require(
        not output("git", "-C", source, "ls-files", "--others", "--exclude-standard"),
        "use a dedicated checkout without untracked source",
    )
    require(not folder.is_relative_to(source), "save results outside the checkout")
    folder.mkdir(parents=True, exist_ok=False)
    if diff:
        (folder / "changes.patch").write_bytes(diff)
    env = {
        k: v
        for k, v in os.environ.items()
        if k in ("PATH", "HOME", "TMPDIR", "DEVELOPER_DIR")
    }
    env["LC_ALL"] = "C"

    def hashes():
        return {file.name: digest(file) for file in (binary, library)}

    ids = hashes()
    metadata = {
        "base": BASE,
        "patch": digest(folder / "changes.patch") if diff else None,
        "os": output("sw_vers"),
        "chip": output("sysctl", "-n", "machdep.cpu.brand_string"),
        "memory": output("sysctl", "-n", "hw.memsize"),
        "xcode": output("xcodebuild", "-version"),
        "files": ids,
        "modes": MODES,
        "filters": FILTERS,
        "metal_environment": "Only MTL_SHADER_VALIDATION=1 on validated legs, unset otherwise",
    }
    (folder / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
    any_failure = False
    for i in range(repeat):
        trial = folder / f"round-{i + 1:02d}"
        trial.mkdir()
        for section, mode, key in schedule():
            case = dict(
                env, GGUF_PROJECTION_ONLY=section, SPLASH_TEST_FORMATS=FILTERS[section]
            )
            if mode.startswith("validated"):
                case["MTL_SHADER_VALIDATION"] = "1"
            print(trial.name, key, flush=True)
            with (trial / (key + ".log")).open("wb") as f:
                proc = subprocess.run(
                    [binary, library],
                    cwd=source,
                    check=False,
                    env=case,
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    timeout=900,
                )
            with (trial / "status").open("a") as f:
                print(key, proc.returncode, file=f)
        counts = audit(trial)
        any_failure |= any(counts)
        require(hashes() == ids, "binary or library changed during testing")
    return int(any_failure)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument(
        "--audit", type=Path, help="read a saved eight-log directory offline"
    )
    choice.add_argument("--source", type=Path, help="dedicated 1.9.3 build directory")
    p.add_argument("--out", type=Path, help="new directory outside the checkout")
    p.add_argument(
        "--repeat", type=int, default=1, help="number of eight-command rounds"
    )
    a = p.parse_args()
    if a.source and (a.out is None or a.repeat < 1):
        p.error("--source needs --out and at least one round")
    try:
        if a.audit:
            rc = int(any(audit(a.audit)))
        else:
            rc = run(a.source, a.out, a.repeat)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print(f"INCOMPLETE: {e}", file=sys.stderr)
        rc = 2
    sys.exit(rc)
