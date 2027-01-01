# Run a SQL Lab script from Python

The script runner opens a configured SQL Lab page, uses the active editor and submits one selected statement at a time without prompts. A script ending in a SELECT produces one local CSV. A script ending in CREATE finishes without a CSV. Add `--each` to export each SELECT into a separate numbered CSV. The [job dashboard](runner.md) offers the same choice and can schedule runs.

Use this only with permission to automate the site, store a dedicated browser profile and run the reviewed statements. No credentials, database clients, drivers or new pip packages are required. If the site requires authentication, complete it through the approved browser workflow first. AutoWeb does not handle authentication or override site security.

## Set up once

Use CMD in the outer folder that contains the installed AutoWeb subfolder. Run the following command and paste the clean HTTPS SQL Lab URL at its prompt. You can also add `--url "https://example.invalid/sqllab/"` with your actual approved address to configure without a prompt.

```cmd
python AutoWeb\tools\sql_script.py --configure
```

This saves the URL locally in `%LOCALAPPDATA%\.autoweb\sql-lab.json` on Windows. Only a path ending in `/sqllab/` or `/sql-lab/` is supported. Keep the URL, SQL and results on approved storage. The runner never sends them to GitHub or the release notes.

## Daily use

Save reviewed UTF-8 SQL beside the outer installer as `query.sql`. For the first run try only `SELECT 1 AS demo;`. The following command runs immediately with the selected browser's current database, catalog and schema. Use fully qualified table names.

```cmd
python AutoWeb\tools\sql_script.py query.sql --limit 10
```

Expect one CSV containing the column demo and value 1. The default output is a timestamped CSV in the current directory. For a file with table creation stages, preview the stage order offline and explicitly enable writes using the following commands. The preview is optional and does not check database permissions or SQL syntax.

```cmd
python AutoWeb\tools\sql_script.py query.sql --plan
python AutoWeb\tools\sql_script.py query.sql --limit 1000 --allow-create
```

- Supported statements include SELECT, WITH … SELECT, and CREATE TABLE [IF NOT EXISTS] name AS SELECT or AS WITH … SELECT. Use semicolons between statements. Quoted semicolons and ordinary comments are handled. The runner checks every stage before opening Edge. Unsupported statements, templates, ambiguous escapes, nested block comments and files exceeding 512 KiB are refused. This check cannot prove a query has no side effects. Use appropriate database grants.
- Each invocation reuses the dedicated SQL Lab browser profile. It reuses one matching page or navigates to the configured URL. Normal Edge windows are separate. Avoid unrelated work in the automated session. Use `--browser chrome` for the dedicated Chrome profile.
- The runner appends a single statement to the active Ace editor, selects the exact added range and checks Run selection. It removes the added text when the editor still matches. It never clears an existing editor or clicks plain Run. A crash or manual edit can leave appended text in SQL Lab. SQL Lab may retain query or editor history.
- The UI row limit is set per statement and checked again at the end. Supported presets are 10, 100, 1000, 10000, 100000, 1000000 and 2000000. This is a result setting. Do not count on it to limit how many rows a CREATE TABLE writes or the amount of data scanned.
- Use `--out "C:\ApprovedFolder\report.csv"` to choose a new file and `--timeout 1800` for longer queries. The timeout defaults to 900 seconds per statement and download. Existing files are never overwritten. A final SELECT must provide a fresh authorized export with a header and at least one data row.

## Resume safely

The runner saves a fingerprint, successful CREATE stage numbers and any pending CREATE inside `.autoweb` beside the SQL file. Keep this directory with the script. Rerunning the same file skips recorded CREATE stages and reruns reads. The checkpoint cannot confirm that tables still exist or contain the intended data. A different script, site or browser cannot reuse the same record. Use a distinct filename for a new reviewed job. Moving, renaming or copying the file without its state loses automatic skip protection.

A pending CREATE is recorded before the click. If its outcome is uncertain, further runs stop. Check Query history and the actual table before deciding. These commands only update the local checkpoint and never submit SQL.

- If stages 1 and 2 are already complete and you verified their tables are equivalent, use `python AutoWeb\tools\sql_script.py query.sql --completed 1 2`.
- Only if stage 2 is pending and you verified that it created nothing and is no longer running, use `python AutoWeb\tools\sql_script.py query.sql --retry 2`.

Run the normal command again once the state is correct. A timeout does not cancel a server-side query. AutoWeb never automatically retries a failed submission.

## Python

From a separate script in the outer folder, after configuration, use the following API.

```python
from AutoWeb.tools.sql_script import run_script

csv_path = run_script("query.sql", limit=1000, allow_create=True)
print(csv_path)
```

Pass `url=` to override the local address for one invocation. For a guided, single read in a new editor, see [SQL Lab export](sql-lab-export.md).

## Opt-in parallel SELECT groups

One controller owns a single SQL Lab page. The default remains sequential. Parallel mode uses the existing active editor and additional empty query editors within that page. It never closes unrelated tabs. SQL Lab may keep newly created editors after the run. Only use this feature for independent, approved read-only statements.

From the installed AutoWeb folder in CMD, configure the approved URL once if needed. Then, only with permission to submit three synthetic SELECTs, run the pilot.

```cmd
python tools\sql_script.py --test-parallel --parallel 3 --browser edge
```

The pilot checks unique random values in three numbered CSV files. The receipt lasts seven days for this URL, browser and release. A failing rerun invalidates the old pilot. You can test widths 2 through 6. Limit concurrency to your site's permitted workload. If your site cannot prove the exact SQL echo, stable editor identity or fresh export link, keep one editor.

Mark complete statements with these standalone comments. Include the final semicolon in each group.

```sql
SELECT 1 AS before_group;
-- autoweb:parallel start
SELECT 2 AS a;
SELECT 3 AS b;
SELECT 4 AS c;
-- autoweb:parallel end
SELECT 5 AS after_group;
```

Save as checks.sql beside the outer setup.py. From the installed folder, first inspect the groups offline and then run only if approved.

```cmd
python tools\sql_script.py ..\checks.sql --parallel 3 --each --plan
python tools\sql_script.py ..\checks.sql --parallel 3 --each --out ..\checks.csv --browser edge
```

Expect checks-1.csv through checks-5.csv in statement order. Within each group, AutoWeb dispatches up to the chosen width before collecting that batch. Downloads are serialized and results must match their exact SQL. AutoWeb restores the original editor contents when still safe. It stops on unexpected changes and never automatically resubmits. Check query history for every submitted stage on failure. There is no automatic cancellation of remote SQL. Only SELECTs may appear inside a parallel group. CREATE stages between groups run one at a time after all earlier downloads finish. In mixed parallel scripts use distinct catalog.schema.table targets and explicit CREATE permission. Every write still requires the journal acknowledgement before dispatch and success confirmation before the next group. Studio's SQL step uses the same markers, per-statement export and pilot requirement. The standalone CSV lookup creates groups automatically when you choose a verified width above one.
