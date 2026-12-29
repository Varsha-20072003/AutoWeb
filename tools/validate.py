"""Run local tests against explicitly selected installed browsers."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browsers", nargs="+", choices=["edge", "chrome", "chromium"])
    args = parser.parse_args()
    tests = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests").glob("*.test.mjs"))
    for browser in args.browsers:
        env = dict(os.environ, AUTOWEB_BROWSER=browser)
        for command in (["node", "autoweb/cli.mjs", "doctor", browser],
                        ["node", "--test", "--test-concurrency=2", *tests],
                        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]):
            subprocess.run(command, cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    main()
