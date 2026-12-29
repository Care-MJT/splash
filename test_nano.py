"""Check the selector or SGF1 on a fresh copy of a local Git checkout."""

import argparse
import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
TREES = {
    "selector": "52ad5e82732d7cab8857f148605c3e67f52b340b",
    "sgf1": "423a16d642a4d051202d0ffa16c2936d3404f734",
}


def passed(name, data, validated):
    if ("Metal GPU Validation Enabled" in data) != validated:
        return False
    if re.search(
        r"\b(skip(?:ped)?|fail(?:ed)?|invalid access|validation error|out.of.bounds)\b",
        data,
        re.IGNORECASE,
    ):
        return False
    lines = data.strip().splitlines()
    hits = [x.split(": largest error")[0] for x in lines if x.endswith(" PASS")]
    expected, last = {
        "index": (1, "token index bound and selection PASS"),
        "token": (37, "token attention PASS"),
        "focused": (24, "Draft CPU comparisons: 48 passed"),
        "strict": (1, "draft_attention_metal_test: PASS"),
    }[name]
    return bool(lines) and lines[-1] == last and len(hits) == len(set(hits)) == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=TREES)
    parser.add_argument("source", type=Path)
    parser.add_argument("logs", type=Path)
    args = parser.parse_args()
    src = args.source.resolve()
    logs = args.logs.resolve()
    logs.mkdir(exist_ok=False)
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=src, text=True
    ).strip()
    tree = subprocess.check_output(
        ["git", "rev-parse", "HEAD^{tree}"], cwd=src, text=True
    ).strip()
    if tree != TREES[args.mode]:
        raise SystemExit("Wrong source tree. Use the branch or tag named in the guide.")
    trial = args.mode == "sgf1"
    failures = []
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("MTL_", "SPLASH_", "MAKEFLAGS", "GIT_"))
    }
    with tempfile.TemporaryDirectory(prefix="nano-") as temp:
        work = Path(temp) / "source"
        subprocess.run(
            ["git", "clone", "-q", "--no-hardlinks", "--no-checkout", src, work],
            check=True,
            env=env,
        )
        subprocess.run(
            ["git", "checkout", "-q", "--detach", commit], cwd=work, check=True, env=env
        )
        with (logs / "build.log").open("x") as build:

            def run(*command):
                subprocess.run(
                    command,
                    cwd=work,
                    env=env,
                    stdout=build,
                    stderr=subprocess.STDOUT,
                    check=True,
                )

            print(commit, tree, file=build, flush=True)
            run("sw_vers")
            run("sysctl", "machdep.cpu.brand_string", "hw.memsize")
            run("xcrun", "metal", "--version")
            make = ["make", "-j6", f"SPLASH_SGF_COMPAT={int(trial)}"]
            lib = "build/splash.metallib"
            token = "build/engine-tests/token-attention"
            draft = "build/engine-tests/draft-attention"
            run(*make, lib, token)
            with (work / lib).open("rb") as stream:
                print(
                    hashlib.file_digest(stream, "sha256").hexdigest(),
                    lib,
                    file=build,
                    flush=True,
                )

            def check(name, binary, *extra, modes=(False, True)):
                for validated in modes:
                    child_env = env.copy()
                    if validated:
                        child_env.update(
                            MTL_SHADER_VALIDATION="1",
                            MTL_SHADER_VALIDATION_REPORT_TO_STDERR="1",
                        )
                    if name == "focused":
                        child_env["SPLASH_DRAFT_FOCUSED"] = "1"
                    stem = name + ("-validated" if validated else "-plain")
                    path = logs / (stem + ".log")
                    with path.open("x") as output:
                        result = subprocess.run(
                            [binary, lib, *extra],
                            env=child_env,
                            check=False,
                            cwd=work,
                            stdout=output,
                            stderr=subprocess.STDOUT,
                            timeout=1800,
                        )
                    ok = result.returncode == 0 and passed(
                        name, path.read_text(), validated
                    )
                    row = f"{stem} exit={result.returncode} " + (
                        "PASS" if ok else "FAIL"
                    )
                    print(row, flush=True)
                    with (logs / "results.txt").open("a") as results:
                        print(row, file=results)
                    if not ok:
                        failures.append(stem)

            check("index", token, "index-only")
            if trial:
                check("token", token)
                for name in ("focused", "strict"):
                    patch = KIT / f"draft-{name}.patch"
                    run("git", "apply", "--index", patch)
                    run(*make, draft)
                    check(
                        name,
                        draft,
                        modes=(True,) if name == "strict" else (False, True),
                    )
                    run("git", "apply", "--index", "-R", patch)
    if failures:
        raise SystemExit("Check the logs for " + ", ".join(failures))


if __name__ == "__main__":
    main()
