# SQL Lab check

Use this diagnostic only with an approved SQL Lab site. It identifies controls that a future query runner could use. It never clicks Run, changes the row limit, submits SQL or downloads data. It cannot confirm actual execution or download behavior.

## Windows

If updating from 3.0.7, copy the current verified GitHub `setup.py` into the outer folder first. The 3.0.8 release is compressed. From that folder, replace DIGEST with the SHA-256 from the trusted release commit and run one command.

```cmd
python setup.py update --sha256 DIGEST --sql-check edge
```

The installer verifies the staged files and rechecks the installed copy before launching the tool. To run the check again, stay in the outer folder and use `python AutoWeb\tools\sql_lab_check.py edge`. Substitute `chrome` for Edge if needed. Add `--local` to disable the upload prompt and all notepad access during the diagnostic.

1. In the new temporary browser's **active blank tab**, open SQL Lab and sign in manually. Stay in that browser tab. The tool checks HTTPS paths ending in `/sqllab/` or `/sql-lab/`. If an existing Results panel is available, show it so the CSV control can be identified. Return to CMD and press Enter.
2. Optionally open a **new query tab inside SQL Lab**. Enter `SELECT 1` and highlight it without executing it. Return to CMD and press Enter. Press `s` to skip instead. The check looks for visual selection markers only. Never edit an existing query for this test.
3. Press Enter in CMD **before** opening LIMIT. Leave its menu open for a few seconds. The tool watches for up to 25 seconds. Retry or skip with `s` if needed. The temporary browser closes, so save any unrelated work elsewhere.
4. Review the preview. Each name refers to a fixed check in `tools/sql_lab_controls.json`. An asterisk means multiple matches. Unrecognized controls may be missing from the summary. A visible selection marker alone cannot prove which SQL is selected.
5. Only if authorized, enter `y` and the **notepad** password to append the preview to the unique text tab named **SQL Lab Check** in `autoweb1`. Enter alone keeps it local. An upload is followed by readback verification. If verification fails, check the destination before trying again.

The report contains a random reference, browser family, recognized control names, match categories, and matching preset limits. It excludes site addresses, SQL, selected text, database and table names, rows, cookies, screenshots, DOM markup, network logs and passwords. No results are sent to GitHub. Keep all work data on the approved system.
