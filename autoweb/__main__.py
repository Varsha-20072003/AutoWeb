"""Run the local CLI with python -m autoweb."""
from pathlib import Path
import subprocess
import sys
from .bridge import AutoWebError, engine_env, node_command

if __name__ == "__main__":
    try:
        command = node_command(Path(__file__).with_name("cli.mjs"), *sys.argv[1:])
        sys.exit(subprocess.call(command, env=engine_env()))
    except AutoWebError as error:
        sys.exit(f"AutoWeb: {error}")
    except KeyboardInterrupt:
        sys.exit(130)
