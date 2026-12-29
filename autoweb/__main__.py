"""Run the local CLI with python -m autoweb."""
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    try:
        sys.exit(subprocess.call(["node", str(Path(__file__).with_name("cli.mjs")), *sys.argv[1:]]))
    except KeyboardInterrupt:
        sys.exit(130)
