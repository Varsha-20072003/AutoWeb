# Using AutoWeb

**[AutoWeb 6 assistant and recipes](assistant.md)**. Use Ctrl+K to reach any page named below. Create includes Explore, Templates, Copilot and Record. Automations includes Schedule, Inbox and Library. Activity includes Approvals, History and Recovery. Windows and private chat integrations remain in preview.

For guided creation, background execution, missed runs and safe draft reviews, use the [everyday guide](everyday.md). Share the [designer master guide](Copilot-Designer.md) with the matching session instructions when requesting a new workflow. The existing registered-task protocol is separate.

## First five minutes

1. Exit previous runners before updating. From the installed AutoWeb folder, open **tools → Start-AutoWeb.bat**. The Windows launcher detaches the runner. A second launch opens the same local Studio. The equivalent terminal command is `python -m autoweb start` in the inner folder.
2. Click **Run sample**. After the run shows **done**, open **Details** and **Show folder**. Open report.xlsx. Data contains North with 36 and South with 12. The sample uses three invented records.
3. Choose **New task**. Pick a template, record a task or start blank. Reusing a template suggests another ID. Review the name and ID before saving. Relative files are resolved under the local workspace shown in Settings. Use Browse on Windows for other approved local paths.
4. Expand each action. Drag or move actions, preview the step list, then save disabled or enabled. Preview checks the definition offline. It cannot test database permissions, UI availability, code safety or live effects.
5. Use **Automations → Run** for a one-off job. Watched tasks scan for matching files. Review any request in **Approvals**. **History → Details** shows each completed step and output folder. Pause holds future jobs. **Stop all** interrupts all workers and pauses the queue. **Settings → Exit runner** stops monitoring. Closing Studio leaves monitoring active.

A browser controls its own named profile. Finish approved sign-in yourself. The existing browser debugger is available with `python -m autoweb studio edge` and has a separate session lifetime. Use it for browser breakpoints, selector suggestions and batch recovery.

## Working with saved tasks

**Settings → Change limits** controls independent jobs. The defaults are four workers in total, two file jobs, two website jobs and one Python process. You can select up to eight workers, four file jobs, four website jobs and two Python processes. Use one worker for strict ordering. Each job ID runs once at a time. Jobs sharing a browser profile wait for each other. Assign jobs- followed by a short lowercase name to start an independent browser profile. A different profile may require a new approved sign-in. SQL Lab uses one controller with [optional parallel SELECT groups](sql-script.md#opt-in-parallel-select-groups). Desktop work runs alone and waits for live chat sessions.

Older queued jobs earn a priority point every ten minutes. **History → Details → Stop this run** interrupts only that worker. Check for side effects before repeating work. **Monthly** allows a day number, the final day, first weekday or last weekday. Short months use their final day when necessary. Weekdays exclude weekends. Specify local holidays under Excluded dates.

Use **Stream and validate a large table** with a CSV, TSV or JSONL source and an XLSX output to write literal cells without buffering the workbook. Data sheets split after 1,048,575 records. All four output types support required columns, exact row count and a unique ID check. The ID index uses scratch SQLite to keep memory bounded. The small workbook reader has its own size limits.


**Match large tables on disk** accepts two CSV, TSV or JSONL tables. Set the primary file on the job and the reference file on the step. Use a shared text or integer key. A text ID such as 001 stays distinct from 1. The reference key must be unique. Left preserves input order and duplicates and adds match-prefixed columns. Inner keeps matches only. Missing lists unmatched input rows. Changes requires unique keys on both sides and reports added, removed or changed IDs. For zero matches an Excel report contains just a Summary sheet. History shows input, output and match counts. Jobs with multiple external tables now bind approval to their contents and snapshot them before any step runs. Queue again after changing a file or adding a file to a combined folder.

**Schedule** shows the next calendar slot in local time. The actual start can move later if the queue is paused or busy, a recorder is open, the desktop is locked, or the task has a run window or needs approval. Event triggers such as file changes have no predicted time. For jobs that follow a successful task, open **Prerequisite** and run that task first.

**History** keeps all waiting, running, review and uncertain runs visible alongside the 300 most recent finished runs. Search by task name, ID or message and narrow the list by status. **Completed today** counts completions since local midnight, including jobs started yesterday.

**Approvals** shows the input and definition. Confirm only work you recognize. If a step already submitted a form, executed a script or ran SQL, a failure in a later step can leave a real effect outside AutoWeb. The job stays on hold. Verify the application and any SQL receipts before resolving. Resolving releases waiting runs. Pause the queue first if they also need checking.

## Daily SQL Lab

Choose **Templates → Copilot SQL assistant**. Set the full SQL Lab page, Edge or Chrome and row limit. Leaving the page blank uses your saved SQL Lab configuration when the job is saved. Choose a dedicated inbox, for example the default Inbox under Settings. Save and enable. Write one UTF-8 file named demo.sql containing `SELECT 1 AS demo;`. Place it in that inbox and wait for **Approvals**. Check the entire file, site and destination. Start with **Approve once**. Check the CSV before using any work data.

- By default SQL Lab uses one existing active editor. It appends a statement, selects exactly the appended range, checks Run selection and submits one stage at a time. It sets the requested LIMIT for each stage and restores it after the last. A result limit cannot constrain the cost or write volume of CREATE.
- SELECT, WITH … SELECT and reviewed CREATE TABLE AS SELECT stages are supported. New templates start with CREATE off. Enable CREATE only for approved writes. Select **Export each SELECT** for numbered CSVs. Otherwise only a final SELECT exports. Empty exports fail closed. A following data action uses the last exported table.
- In a job SQL file, use `DATE '{{today}}'` or `DATE '{{yesterday}}'` for local calendar dates. The date is the local date of the original queued run, including after a wait or retry. Check it in Details. Queue a fresh run to use a new date. Optional database, catalog and schema fields verify visible selections where the site exposes the matching controls. A mismatch stops the job. Leave them blank to use the current context and fully qualify table names.
- Every different downloaded file requires a new review. For a recurring report use **Daily SQL report** with a fixed file, or an interval or weekday trigger. Check the job timeout for long scripts.
- The stable query snapshot lives in Jobs. For a pending CREATE, check database history and the table. Use the matching snapshot and exact URL/browser with the [SQL reconciliation commands](sql-script.md). Resolving a queue entry alone does not clear a pending database stage.

## Python and Copilot

For the **Copilot** page, see [request setup, synthetic checks and CSV reconciliation](copilot.md). Start in manual mode. Teams and web automation require site-specific controls and a successful test. Input files and result rows stay local by default. Only the verified private Edge pilot supports a separately approved CSV projection.


The Python assistant template watches *.py. AutoWeb checks the bytes, shows the source and requires an explicit decision. Approve once or trust that exact revision under this job. The interpreter runs in isolated mode with a reduced environment and the new output folder as its current directory. Standard output and errors stay there. The script still has your Windows permissions and can access network services. Never trust code you cannot review. Sidecar imports and interactive prompts are unsuitable for these jobs.

**Handoff** creates Copilot.txt alongside the output. Check the files and attach them in the intended Microsoft 365 Copilot or VS Code chat only where permitted. The destination field is descriptive. A download gives no reliable information about the originating chat. VS Code uses manual handoff.

**Deliver** is an advanced browser action for a tested web composer. It requires an exact HTTPS conversation URL, visible account identifier, unique account, file input, attachment, message, Send and receipt selectors, an explicit message and a list of allowed column names. Place it last, immediately after a CSV, TSV or JSONL export. Review the field values and authorization to share data before approving the job. The worker verifies an empty draft, the destination, column names, uploaded filename and fresh receipt count. Upload itself shares data. A column allowlist cannot classify sensitive values. A missing or ambiguous control stops execution. Never repeat a delivery without checking the destination. The generic adapter has not been validated against a live Copilot tenant.

## Browser and desktop

- Record opens a dedicated browser. Recording reserves the runner until you finish or cancel. Return to **Record** to continue after switching pages. Complete sign-in before pressing Start recording. Perform actions and choose Finish. Review skipped interactions and fill variables. Action cards support browser branches, row loops, named inputs and advanced workflow JSON. Use `row.id` for the current record in an each block. Supply `end` for every open block. Do not put passwords or keys in the editor.
- Windows recording uses **List windows**, then an exact visible target. Hover over a control and press **Ctrl+Alt+F8** to mark it. Repeat for each desired action and finish capture. Named mode records Invoke targets. Uncheck it for window-relative clicks. The recorder never records text or global key sequences. Insert shortcuts, waits, fills and other actions explicitly. Add a focus action before replay if the target is in the background.
- **Wait** allows up to 15 seconds for a unique window and optional named control. **Focus** restores a minimized window and preserves a maximized one. For coordinate steps, keep the recorded window size and scaling and leave the pointer alone. If a named control cannot be invoked, choose a supported control. Capture never runs it as a test.
- The desktop library supports launch, focus, wait, move, minimize, maximize, restore, close, named invoke and fill, click, double, drag, scroll, copy, paste and a small shortcut list. Use exact application paths, titles and control names or #automationId. Window-relative coordinates require matching width, height and DPI. Keep the target visible and unobstructed. Do not use coordinate actions near sensitive controls.
- **Ctrl+Alt+F10** is the emergency stop on Windows. Check Settings for availability before running. If another application owns that shortcut, desktop tasks are blocked. A stop cannot undo work already submitted.

## Operations and troubleshooting

| Situation | What to do |
| --- | --- |
| No new task appears | Confirm the runner is active, the job enabled and the pattern correct. Files must stay unchanged between scans. Identical contents are processed once per watched job. |
| Another tab changed the task | Keep a local record of your edits, reopen the latest definition and merge them. Older drafts cannot silently replace a changed definition. |
| Unsupported file in an inbox | Narrow the filename pattern. Use .sql for SQL Lab or .py for Python. Keep each script at or below 512 KiB. Other matching files still get checked. |
| Database or schema changed | Inspect the selected database, catalog and schema. Check Query history and any pending CREATE stage before trying again. |
| Review file changed | Reject the stale review. Wait for the new file or start a new manual run. |
| Uncertain | Inspect the application and any applicable SQL journal. Only then choose I verified the outcome. Queue a new attempt only when all effects are understood. |
| Browser already running | Close the other AutoWeb session gracefully. Check the profile before retrying. |
| Job waiting | Check pause state, desktop lock, time window, prerequisites, permissions and the review queue. |
| Studio disconnected | Launch the BAT again to open a fresh private tab. Keep the link private. |
| Need support | Settings exports status and capabilities without task definitions or input content. Review the diagnostic file before sharing. |

Weekdays use local time. The optional days list uses Monday 0 through Sunday 6. Intervals start at registration. Catch-up coalesces missed times on wake. A startup trigger fires on runner startup. Optional Windows sign-in startup uses a current-user Run entry and needs local policy permission. AutoWeb cannot wake a powered-off computer. A locked desktop defers interactive work. A running interactive action interrupted by lock requires review.

Settings shows the local data root. Job versions, run details, file paths, arguments and inputs are private. The default is %LOCALAPPDATA%\.autoweb\runner. Keep this outside shared folders. Processing holds snapshots, Output holds per-run files and Archive holds copies. Originals are untouched. Clean history removes old finished run details and staging copies. It preserves outputs, duplicate markers, archives, active holds, job definitions, grants and SQL journals. Monitor disk space. Use Options to revoke approvals and disable obsolete tasks.

## Code and CLI

Run from the installed folder with AutoWeb importable. Custom code belongs outside managed files.

```python
from autoweb import Job

job = Job("Weekly totals")
job.trigger("weekdays", time="09:00", days=[0])
job.step("sample").step("group", key="region", column="amount")
job.validate(required=["group", "total"]).export_excel("totals.xlsx")
print(job.preview())
job.save()
print(job.run())  # Queues an extra manual run
```

```javascript
import { queueJob } from './autoweb/index.mjs';
console.log(await queueJob('weekly-totals'));
```

```cmd
python -m autoweb doctor --json
python -m autoweb describe --json
python -m autoweb jobs list
python -m autoweb jobs template first-report
python -m autoweb jobs check weekly-totals
python -m autoweb jobs run weekly-totals
python -m autoweb jobs history
python -m autoweb jobs export weekly-totals
```

Queue commands require an active runner to consume the queue. CLI import creates a disabled job under a new ID. Existing IDs are protected. Use Studio to edit the existing task or choose another ID. In Python, save after changing a Job before calling run(). Generated code queues an already registered job. Export JSON for portable definitions. The action catalogue is available through describe --json. Use stream for incremental CSV, TSV or JSONL validation and export. Sorting, comparison, joins, reports and basic XLSX tables materialize records in memory. Use the existing browser batch projects for per-row checkpoints.

## Windows pilot checklist

Run these from the inner installation folder with the runner stopped.

```cmd
python -m autoweb doctor edge --accessibility
python -m autoweb doctor chrome
python tools\validate.py edge chrome
tools\Start-AutoWeb.bat
```

Check the sample workbook, second launch, tray actions, emergency hotkey, lock and wake, work profile sign-in, per-control capture on a disposable window, mixed display scaling, file dialogs and DPAPI. Use synthetic SELECT values for the SQL pilot. Test delivery only with approved synthetic data on a test account. Verify no managed browser block occurs. Measure idle CPU and RSS over 24 hours with normal schedules. Targets are under 1% idle CPU, under 100 MB idle runner RSS and three seconds for startup on a reference Windows machine. These are validation targets. Testing on Linux does not certify them.

## Library, branches and drafts

- Pin an enabled manual task in **Automations** for one-click access on Home. **Library → Use as template** creates a new editable task. Review the copied steps and paths. Approvals stay with the original. The progress bar shows the current step number, not elapsed time.
- Use **Library → Add location** to remember a local file, directory, website or Windows executable. Pick a saved location next to the corresponding field when building a task. The builder copies the value. Removing the alias later leaves the task unchanged. Copilot cannot resolve Library locations.
- Use **Keep draft** to save a work in progress. Optional autosave records changes after leaving a field. Drafts are stored in your local runner database, up to 30 recent entries. Drafts older than 30 days are removed when Studio starts. If the saved task changed before recovery, the editor opens a copy with an empty ID. Drafts cannot run until validated and saved as tasks. Never put passwords in draft fields.
- Use **If the table has at least this many rows**, add actions, optionally choose **Otherwise**, add alternatives and finish with **End condition**. Conditions inspect the in-memory table. Use Read after a file download. Streaming writes a file without populating the in-memory table. You can nest eight levels. Open **Flow outline** to jump between steps. Preview rejects misplaced branches or numeric skips that cross a branch.
- A job's complete definition determines whether review is required, including steps inside conditional branches. History records only actions that actually ran and offers local guidance after failures.

```python
from autoweb import Job

job = (Job("Review volume")
       .step("sample")
       .if_rows(10)
       .step("split", size=10)
       .otherwise()
       .export_excel("small.xlsx")
       .end_if())
print(job.preview())
```

## Scheduling around holidays and other tasks

In **New task**, choose **Every day**, **On weekdays** or **Monthly**. Enter excluded dates as comma-separated YYYY-MM-DD values. Up to 366 dates are supported. Local time follows the PC. **First weekday** and **Last weekday** move within the month to an available weekday. A numbered day or **Last day** skips an excluded date. When catch-up is enabled a missed eligible slot can still run later. For a strict blackout, disable catch-up and pause the queue before the blackout begins.

To wait for two reports, save both tasks first. In the third task choose **After all selected tasks finish**, check both names and set the third task's own source if needed. Only successful local runs finished since the third task was saved count. AutoWeb takes the oldest unused success from each of 2–20 distinct jobs. It remembers each set once, even after a restart. This pairs completions in order without comparing business dates or automatically merging outputs. Check dates in your inputs. Use the single prerequisite trigger to pass one report directly to its successor.

If one task fails, check **History** and resolve the cause. A Copilot completion cannot start another task. Editing the dependent definition resets its start point. Keep history for any completions still waiting for their partners. If a group run fails, resolve any external effects and supply a new complete set. Cycles and manual starts of group tasks are blocked.

These examples preview definitions locally. To use the group, save two manual tasks named `north` and `south` first. Save the group before running either upstream task.

```python
from autoweb import Job

month = (Job("Month end")
         .trigger("monthly", day="last-weekday", time="17:00",
                  holidays=["2027-12-31"], catchup=False)
         .step("sample").export_excel("month.xlsx"))
group = (Job("After both").after_all("north", "south")
         .step("sample").export_excel("finished.xlsx"))
print(month.preview())
print(group.preview())
```
