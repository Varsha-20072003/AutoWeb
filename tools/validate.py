"""Run local tests against explicitly selected installed browsers."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", action="store_true", help="Run one Node test file at a time")
    parser.add_argument("browsers", nargs="+", choices=["edge", "chrome", "chromium"])
    args = parser.parse_args()
    tests = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests").glob("*.test.mjs"))
    failures = []
    for browser in args.browsers:
        env = dict(os.environ, AUTOWEB_BROWSER=browser, AUTOWEB_PYTHON=sys.executable)
        concurrency = 1 if args.serial else 2
        stages = [
            ("doctor", ["node", "autoweb/cli.mjs", "doctor", browser]),
            ("Node tests", ["node", "--test", f"--test-concurrency={concurrency}", *tests]),
            ("Python tests", [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]),
        ]
        for label, command in stages:
            print(f"[{browser}] {label}", flush=True)
            try:
                code = subprocess.run(command, cwd=ROOT, env=env).returncode
            except OSError as error:
                failures.append(f"{browser} {label} could not start ({error})")
            else:
                if not code:
                    continue
                if code in (-2, 130, -1073741510, 3221225786):
                    return 130
                failures.append(f"{browser} {label} (exit {code})")
            if label == "doctor":
                print(f"[{browser}] Browser unavailable. Skipping both test suites.", flush=True)
                break
    if failures:
        print("Validation failed. See the test output above.", file=sys.stderr)
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
        return 1
    print("Validation passed for " + ", ".join(args.browsers))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
