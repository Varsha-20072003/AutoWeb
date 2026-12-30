# Export a SQL Lab query to CSV

For automatic SQL files, same-tab execution and resumable CREATE stages use the [script runner](sql-script.md).

Use this tool only on an approved SQL Lab site and a read-only database account with export permission. The Python entry point uses the installed AutoWeb engine and browser. The export command never reads the notepads or uploads the report. The site itself can save queries and tab history, even during preparation.

## First use on Windows

If upgrading from 3.0.x, replace the **outer** `setup.py` with the trusted 3.1 installer first. See [Distribution](distribution.md). Run these examples in Command Prompt in the outer folder alongside the installed AutoWeb subfolder. The default browser is Edge. Add `--browser chrome` to use Chrome.

Use a temporary profile by default. Append `--reuse` to a command only when permitted to retain sign-in and browser data. For Edge this is the same dedicated profile as `p` in the [diagnostic](sql-lab-check.md).

Try preparation without submitting a query. This creates an internal query tab and changes LIMIT. In interactive mode, the browser stays open for review until you press Enter in CMD.

```cmd
python AutoWeb\tools\sql_lab.py --sql "SELECT 1 AS demo" --limit 10 --prepare
```

Then run a small export in a folder approved for storing data.

```cmd
python AutoWeb\tools\sql_lab.py --sql "SELECT 1 AS demo" --limit 10
```

1. Open your approved SQL Lab page in the browser started by AutoWeb. Sign in manually. Check the active database, catalog and schema before continuing. A new SQL Lab tab normally inherits this context. The tool does not select a database for you.
2. If necessary, handle any Edge prompt according to your organization's policy. Use Ctrl+L on an extension error page. At the find prompt, `n` opens a new window in that same session. If the browser closes, press Enter and use `r` when offered. Stop if blocked by IT.
3. Keep one SQL Lab page in that session. Press Enter in CMD, verify the site and press Enter again for a **new query editor**. To open it yourself, type `m` at the site check and press Enter. Wait for the prompt before using the circled **+** at the far right of the SQL Lab query tabs, beside the three dots. Leave the new editor active and untouched, then press Enter in CMD. Never paste work SQL into the terminal or the notepad.
4. Review the new tab, database, SQL selection and LIMIT. Type `run` in CMD to submit once. Enter cancels. Leave the tab and browser alone until the command finishes. AutoWeb closes its own browser. Existing SQL Lab query text is left alone.
5. Check the printed CSV path, header, row count and value. For this example expect column `demo` and one data row containing `1`. By default the CSV is timestamped in the current directory. Use `--out` for a specific **new** CSV path in an existing approved folder.

### If New tab failed in 3.1.0

The 3.1.0 error about identifying a New tab button and query tab list occurred before placing SQL or clicking Run. Upgrade with the existing 3.1 installer. Version 3.1.2 ignores close buttons identified as tabs, distinguishes the query tab strip from Results and waits for duplicate controls to disappear while crowded tabs load. If it cannot locate a unique control, interactive mode offers manual setup in the same browser. Use the circled **+** inside SQL Lab only when a new query editor has not opened. The browser tab button and the site menu near Settings serve other purposes.

If you switch to an existing tab, AutoWeb will ask you to try again. Use a new tab or enter `q` to quit. A newly detected tab with unexpected content is left alone. Preparation and error prompts let you review the window before closing. Automatic mode still stops without prompting if it cannot verify a new editor.

## Daily work

Save one reviewed query in a UTF-8 file outside the managed installation. Use a file for sensitive SQL so the query does not appear in shell history. Set the row limit on each invocation. The available presets are 10, 100, 1000, 10000, 100000, 1000000 and 2000000. Check with the database owner before large exports. Server and SQL limits may return fewer rows.

```cmd
python AutoWeb\tools\sql_lab.py --file query.sql --limit 1000 --reuse
```

For repeat runs, `--url` opens a trusted HTTPS path ending in `/sqllab/` or `/sql-lab/`. Omit parameters, fragments, tokens and credentials. Use `--yes` only with a verified URL, existing sign-in, correct database context and permission to submit without review. It skips prompts and stops if sign-in or editor checks fail. Replace the example domain locally.

```cmd
python AutoWeb\tools\sql_lab.py --file query.sql --limit 1000 --reuse --url "https://example.invalid/sqllab/" --yes
```

The equivalent Python API works from a script in the outer folder. No pip packages are required.

```python
from pathlib import Path
from AutoWeb.tools.sql_lab import export_csv

sql = Path("query.sql").read_text(encoding="utf-8-sig")
csv_path = export_csv(sql, limit=1000, reuse=True)
print(csv_path)
```

Pass `output="report.csv"` for a fixed name. For unattended mode pass `url="https://example.invalid/sqllab/"` and `yes=True` after replacing the address. `timeout=300` sets the seconds allowed separately for results and the download, up to 3600. `prepare=True` returns None without pressing Run.

## Checks and recovery

- Supply one plain SELECT or WITH … SELECT. The input checks reject many unsafe or ambiguous statements, backslash escapes and templates. They cannot enforce read-only semantics for every dialect or function. Use database permissions.
- The runner expects English Superset-style tabs, Ace, a distinct Run selection button, the LIMIT menu and a new same-site Download to CSV link under Results. It uses visible site controls. It never substitutes plain Run or retries a submission. After a run it checks LIMIT again and restores it if reset. Each new run explicitly selects it.
- The runner checks any displayed SQL code against the input, rejects old export links and waits for the matching download. A missing link, a query error, zero rows, a different export URL or a changed editor can stop the export. **Review Query history before retrying**, especially after a timeout. A missing file does not prove the query failed.
- CSV validation expects UTF-8, a header, at least one data row, consistent columns and no more data rows than requested. Staging uses a temporary directory beside the output. Do not run unrelated downloads in this browser. Original CSV values are preserved. Import untrusted values as text in spreadsheet tools.
- Keep work data on approved storage. When troubleshooting, share only the short AutoWeb error and the step where it occurred. Do not send SQL, result rows, site addresses, authentication details or screenshots with sensitive content.
