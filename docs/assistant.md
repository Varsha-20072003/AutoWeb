# AutoWeb 6 preview | Your first five minutes

[Install or update on Windows](start-here.md) · [Everyday examples](everyday.md) · [Copilot instructions](Copilot-Designer.md) · [Engineering handover](AGENTS.md)

Start in the outer folder containing `setup.py`. After the one-time installation, the only daily command is

```cmd
AutoWeb\tools\Start-AutoWeb.bat
```

Use **Home → Check my computer**. Python, Node, browser detection, disk space and Windows controls are checked locally. Choose a browser test only when ready. Silent starts a temporary background browser. Visible opens a temporary window. Both check a blank page and close it. Neither tests your work site. A blocked desktop feature does not prevent a local spreadsheet report.

## Make a report with no accounts or input files

1. Open **Create → Try a recipe**. Leave the minimum at 1 and use `regional.xlsx`. Choose **Review steps**.
2. Review the sample, validation, checkpoint and workbook. **Preview** shows when it runs, where the result goes and whether it needs you. **Save task → Save for testing** leaves it disabled.
3. Choose **Automations → Test → Queue supervised test**. Wait for completion in **Activity**. A supervised test executes real steps. Only the sample uses synthetic inputs by design.
4. In **Reports → Preview**, expect three data rows. **File options → Download a copy** saves an additional local copy. The Summary total is 48, the Data sheet highlights 12, and By group shows North 36 and South 12. Older Excel versions may render charts differently.
5. Use **Automations → Enable** after checking the output. This example runs on demand. Set a weekday trigger in Edit, test again and enable to make it recurring.

For a faster introduction, choose **Home → Guided setup → First report**. Its Data sheet contains the two grouped totals directly.

## Find anything in Studio

| Destination | Common tasks |
| --- | --- |
| Home | Check the laptop, see today’s jobs, practice in Academy |
| Create | Describe a goal, open Explore, Templates, Record or Copilot, import JSON |
| Automations | Edit, test, enable, view Schedule, Inbox or Library |
| Activity | See progress, Approvals, History or Recovery |
| Reports | Inspect results, compare two completed reports, download or archive a verified copy |
| Settings | Change speed and quiet hours, see Connections and Troubleshooting, exit the runner |

**Ctrl+K** finds pages and examples. In the builder, selecting an action from search adds it to your draft. **Show all tools** reveals the secondary pages together. **Options → Compare** highlights fields and step positions changed from an earlier version. **Open revision** opens that revision in the builder. Review and save it to make it current.

**Create → Describe your task** uses local keywords and a 24-hour time. Try “Make a CSV chart with grouped totals every weekday at 09:30”. Pick a suggestion, confirm the timing and enter the source and column names. The assistant only applies the fields shown in the form. Add any other steps in the builder. For a more complex request, use **Create → Copilot → New draft**. Choose approved aliases. Optional terminology is included in that request’s instructions. Only share definitions allowed by your organization. Saved terms are loaded explicitly. Review all proposed steps and any source code before adopting a draft. Follow the [private chat guide](copilot.md) for the separate verified Teams pilot.

## Work with real files

- Start with an approved, disposable CSV copy. In a task starting with Read, drop a CSV or TSV into **Column mapping** to read a single header line. Choose output names and clear any unwanted columns. **Add mapping step** appends a step, so move it immediately after Read. Use Browse or enter the real path separately. The browser cannot expose the original path from a drop. The local header reader supports up to 256 unique columns.
- **Check numeric columns, dates and totals** verifies amounts and the expected date. **Create a formatted Excel chart and total** accepts up to 100,000 rows and Excel-safe numeric precision. Add totals by group and a threshold to flag low amounts. Use disk-backed Match for larger comparisons and Stream for incremental file I/O.
- **Keep new and changed rows** uses a unique ID. The first regular run includes all rows. Later runs compare to the last successful regular run of this definition. Select an optional numeric column to add `previous_value`, `difference` and `change`. New IDs have blank prior amounts. A failed run or test cannot replace the baseline. Missing IDs require **Compare** or **Match → changes**. A clean run with no changes can be saved with **Export → changes.xlsx**. A chart requires at least one row.
- IDs must be unique in each input. Row fingerprints and the optional comparison amount stay in the local job database. Changing the task or pruning its last baseline restarts the comparison. Keep that workspace on approved storage.
- To combine two reports, save both producer jobs first. Have each export a table with matching columns. For a new job with supervised testing, select **After all selected tasks finish**, choose both jobs, set **Pair reports by → date**, leave the source blank and add **Combine verified reports from prerequisite tasks** first. Use sheet `Data` for workbooks with a summary sheet. Add Export. Run the parents once for the test. After activation only new successful regular runs count. Date means the scheduled local day or, for unscheduled work, the local queue day. Retries preserve it. The earliest complete set runs first. A late report can finish an older date later. Multiple results for the same day are paired in finish order. **Arrival** retains the earlier behavior. Inspect missing inputs in **Activity → Recovery**. Keep the parent reports unchanged until consumed.
- **File options** supports verified final tables up to 8 MiB. Comparison reports counts of added, removed and changed rows for an exact key. Excel comparison uses the Data sheet. The archive action copies the verified file into Archive without replacing anything. Use **Details → Show folder** on Windows for large files or older results without receipts. Cleanup removes old history and staged inputs. It preserves generated outputs.

## SQL Lab and daily changes

1. Use a locally authorized SELECT. Start with `SELECT 1 AS demo`. Choose **Create → SQL Lab**, your approved URL, the query file and output. Verify database, catalog, schema, limit and the exact query. The assisted mode needs **Activity → Start now**. After a successful visible rehearsal, test **Silent** separately before enabling it. Managed sign-in or policy can prevent silent mode.
2. SQL scripts use the selected text in the existing editor. Keep each statement separate. The adapter checks the LIMIT control for each stage and restores the configured limit. Inspect the completion warning if the final CSV reaches the configured limit. That warning cannot prove completeness. Check query history before any repeat. [Multi-stage SQL and verified parallel groups](sql-script.md) cover CREATE journals and the required editor pilot.
3. For dates, use `DATE '{{previous_business_day}}'`, `DATE '{{month_end}}'`, `DATE '{{previous_month_end}}'`, `DATE '{{today}}'` or `DATE '{{yesterday}}'`. A previous business day skips weekends and excluded schedule dates. Month-end means the calendar date. Named bindings such as `SELECT {{param.asof}} AS report_day, {{param.n}} AS sample` use `{"asof":"2026-04-30","n":10}`. The date binding produces its own DATE literal. Use whole integers or ISO dates only. Review the whole script with the bindings.
4. For approved numeric IDs, start with **Create → Copilot → Build a SQL lookup**. Use a local CSV and an authorized SELECT with one `IN (:accounts)` placeholder. Follow [recurring input checks](everyday.md#work-with-files-sql-and-windows). A lookup stays a single job. Add a separate local task with **After another task succeeds** to read its Data sheet, filter to matched rows, validate unique IDs, compare values with the change filter and export Excel. Enable the dependent task before the next normal lookup run. This compares successive successful reports, which can differ from consecutive calendar days.

## Laptop, recording and recovery

- Closing the Studio tab leaves the runner active. Use **Settings → Start at sign-in** if permitted. Sleep or shutdown stops processing until the laptop wakes and the runner is active. Use **Activity → Recovery → Recover date** for missed work. An unreachable approved site waits before dispatch. Use **Check now** after reconnecting. An uncertain submission always requires manual reconciliation.
- **Quiet** uses one worker. **Balanced** adjusts concurrency on Windows with load, available memory, battery and recent input. **Performance** uses configured limits subject to safety caps. Use quiet hours or Do not disturb for visible work. A silent browser never falls back to a visible one. Some tasks have to wait for you. Typical durations use the median of up to ten recent successful runs after at least two samples.
- Use **Create → Record** for separate browser or Windows recordings. In Windows, use Ctrl to select up to eight windows with unique app and title pairs. Press Ctrl+Alt+F8 on each intended control in order. The recorder inserts focus changes and waits before named invokes. No keyboard stream is recorded. Use **Insert saved steps** in another task to compose these recordings. Recheck paths, spreadsheet focus and permissions. Use exact named controls whenever possible. Only waits can accept a list of alternative names. Ambiguous alternatives stop the wait. A write always needs its own exact target. A size or DPI mismatch stops coordinate replay. Ctrl+Alt+F10 is the Windows emergency stop.
- Use **Save local progress** between local transformations and the first export. An explicit retry can load up to 32 MiB of verified rows if the exact revision, inputs and runtime still match. The checkpoint stays under Processing until history cleanup. This action excludes external operations. Keep SQL receipts and verify any uncertain outcome before resubmitting.

## Code and reusable forms

[The sample recipe](../examples/regional.recipe.json) uses a version 3 authoring format. It expands into an ordinary disabled version 2 job. Existing version 1 and 2 jobs keep their schema. Studio and both code APIs use the same Python validator. Save the original recipe separately to reuse its form.

From inside the installed AutoWeb folder, inspect the sample without registering it.

```cmd
python -m autoweb jobs check examples/regional.recipe.json
```

```python
from pathlib import Path
import json
from autoweb import Job

recipe = json.loads(Path("examples/regional.recipe.json").read_text())
task = Job.from_recipe(recipe, filename="weekly.xlsx", minimum=2)
print(task.preview())
```

```js
import {readFileSync} from 'node:fs'
import {compileJob} from './autoweb/index.mjs'

const source = JSON.parse(readFileSync('examples/regional.recipe.json', 'utf8'))
const job = await compileJob(source, {filename: 'weekly.xlsx', minimum: 2})
console.log(job.steps)
```

Use a new ID before saving a copy. Python `task.save()` can replace an existing task by ID. `task.test_run()` queues the supervised run. Wait for success and review the output before `task.activate()`. In JavaScript use `testJob`, `activateJob` and `queueJob` on the saved ID. The running coordinator enforces approvals. Values replace whole `{"$param":"name"}` fields. Input types are text, date, integer and filename. Components contain flat action lists. Use `{"use":"component_name"}` in steps, up to 200 expanded steps. Output keys refer to one-based file steps after expansion. Dependencies use the existing after or after_all trigger. Named files appear in the run receipt. Definitions carry no local approvals.
