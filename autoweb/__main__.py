"""Run the local CLI with python -m autoweb."""
from pathlib import Path
import subprocess
import sys
from .bridge import AutoWebError, engine_env, node_command

if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["copilot"]:
            from .jobs.copilot import main
            sys.exit(main(sys.argv[2:]))
        if sys.argv[1:2] in (["start"], ["jobs"], ["describe"]) or sys.argv[1:] == ["doctor", "--json"]:
            from .jobs.runner import main
            sys.exit(main(sys.argv[1:]))
        command = node_command(Path(__file__).with_name("cli.mjs"), *sys.argv[1:])
        sys.exit(subprocess.call(command, env=engine_env()))
    except (RuntimeError, OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"AutoWeb: {error}")
    except KeyboardInterrupt:
        sys.exit(130)
