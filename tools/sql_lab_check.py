"""Inspect SQL Lab controls in a temporary browser and optionally share a fixed-format summary."""
import argparse
import getpass
import json
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import warnings

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import setup  # noqa: E402

NOTE = "autoweb1"
TITLE = "SQL Lab Check"
SPEC = json.loads((HERE / "sql_lab_controls.json").read_text(encoding="utf-8"))
KINDS = ("absent", "multiple", "button", "link", "tab", "role-button", "trigger", "label")
MENUS = ("unobserved", "role-menuitem", "role-option", "ant-dropdown", "ant-select", "dropdown-li", "menu-button")


def require(ok):
    if not ok:
        raise ValueError("Unexpected diagnostic data")


def describe(state):
    # Rebuild every line from local constants. Never upload raw subprocess
    # output, dynamic selectors, page text, file contents or error messages.
    require(type(state) is dict and set(state) == {"counts", "labels", "menu", "options"})
    counts, labels = state["counts"], state["labels"]
    menu, options = state["menu"], state["options"]
    require(type(counts) is list and len(counts) == len(SPEC["selectors"]))
    require(all(type(n) is int and 0 <= n <= 2 for n in counts))
    require(type(labels) is list and len(labels) == len(SPEC["labels"]))
    require(all(type(k) is str and k in KINDS for k in labels))
    require(type(menu) is int and 0 <= menu < len(MENUS))
    require(type(options) is list and len(options) == len(SPEC["limits"]))
    require(all(type(flag) is bool for flag in options))
    require((menu > 0 and sum(options) >= 2) or (menu == 0 and not any(options)))
    matches = [key + ("*" if n == 2 else "") for key, n in zip(SPEC["selectors"], counts) if n]
    actions = [key + "=" + kind for key, kind in zip(SPEC["labels"], labels) if kind != "absent"]
    presets = [str(limit) for limit, seen in zip(SPEC["limits"], options) if seen]
    return ["Controls  " + (" ".join(matches) or "none matched"),
            "Labels  " + (" ".join(actions) or "none matched"),
            "Menu  " + " ".join([MENUS[menu], *presets])]


def report(result, browser):
    require(browser in ("edge", "chrome", "chromium"))
    require(type(result) is dict and set(result) == {"base", "selection", "limits"})
    lines = ["AutoWeb SQL Lab Check v1 / " + browser + " / " + secrets.token_hex(4),
             "Only recognized controls shown. * means multiple matches."]
    for key, title in (("base", "Initial view"), ("selection", "Selection check"), ("limits", "Limit menu")):
        data = result[key]
        if data is None and key != "base":
            lines.append(title + " skipped")
        else:
            lines.extend([title, *describe(data)])
    return "\n".join(lines)


def upload(summary, password):
    tabs = setup.api(NOTE, "tabs", password)["tabs"]
    targets = [t for t in tabs if t["title"] == TITLE]
    require(len(targets) == 1 and targets[0]["type"] == "text")
    target = targets[0]["id"]
    require(re.fullmatch(r"t_[a-zA-Z0-9_-]{1,64}", target))
    path = "tabs/" + target
    response = setup.api(NOTE, path + "/append", password, {"text": "\n\n" + summary + "\n"})
    require(response.get("ok") is True and response.get("tabId") == target)
    saved = setup.api(NOTE, path + "/data", password)
    require(saved["id"] == target and saved["title"] == TITLE and summary in saved["data"]["text"].replace("\r\n", "\n"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", nargs="?", choices=("edge", "chrome", "chromium"), default="edge")
    parser.add_argument("--local", action="store_true", help="Print only. Never contact the notepad.")
    args = parser.parse_args()
    node = shutil.which("node")
    if not node:
        sys.exit("Node.js 22.4+ is required on PATH.")
    print("SQL Lab check. No SQL execution, screenshots or result downloads.", flush=True)
    result = subprocess.run([node, str(HERE / "sql_lab_check.mjs"), args.browser], stdout=subprocess.PIPE)
    if result.returncode:
        sys.exit("Browser check failed. Nothing was sent to the notepad.")
    if not result.stdout:
        print("Cancelled. Nothing was sent.")
        return
    require(len(result.stdout) <= 8192)
    summary = report(json.loads(result.stdout), args.browser)
    print("\n" + summary + "\n")
    if args.local:
        return
    print("Review the report above. Share only if your organization permits it.")
    if input("Append this report to aiaska.me/autoweb1 > SQL Lab Check? [y/N] ").strip().lower() != "y":
        print("Local only. Nothing was sent.")
        return
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Notepad password (hidden, never your work password): ")
        require(password)
        upload(summary, password)
    except (OSError, ValueError, KeyError, TypeError, getpass.GetPassWarning):
        sys.exit("Could not verify delivery. Check the SQL Lab Check tab before retrying. "
                 "The report is above. No automatic retry was made.")
    print("Verified report in autoweb1 > SQL Lab Check.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("Check interrupted.")
    except (ValueError, TypeError, OSError, KeyError):
        sys.exit("Could not validate the local report. Nothing was sent.")
