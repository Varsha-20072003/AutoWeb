# AutoWeb 4.0.0-rc.1

Use the [Windows guide](start-here.md) to update directly from an earlier installation. The installer includes the work from betas 4, 5 and 6. There are no intermediate installations or new packages. Keep Python 3.10+, Node.js 22.4+ and an approved installed browser. This is a release candidate. Windows desktop and live private chat testing remain open.

## First ten minutes

1. Finish active work, exit the runner from the tray, update and verify from the outer folder. Reopen Studio. Check **Approvals** and **History**. Reconcile any uncertain run before repeating it. Keep existing SQL journals.
2. Choose **Templates → First report**, save and enable. Run it once and open **History → Details → Show folder**. In report.xlsx, the Data sheet should show North 36 and South 12. Pin this manual task in **Automations**. The shortcut appears on Home.
3. In **Library**, use that task as a template. Enter a new name, choose **Keep draft** and reopen the draft. Try a [row-count branch](runner.md#library-branches-and-drafts). The flow outline jumps to a step. A draft cannot run until saved as a task.
4. Try [Copilot in manual mode](copilot.md) with the sample. Download the instructions for this specific request. Only the exact registered workflow is accepted. Edit the sample and try the old request again to check that the task must be reviewed and registered again.
5. For local schedules, save two independent sample tasks and a third task that waits for both. Run the first two and check the timeline. See [calendar and dependency examples](runner.md#scheduling-around-holidays-and-other-tasks).

## Choosing a workflow

| Goal | Start here | Check before using real data |
| --- | --- | --- |
| Reconcile two tables | [Match large tables on disk](runner.md#working-with-saved-tasks) | Use a unique reference key. Try duplicate keys, leading zeroes and a missing row. Keep space for local staging, indexes and output. |
| Run several SQL statements | [SQL Lab scripts](sql-script.md) | Stay sequential initially. Parallel groups require a separate pilot. Each CREATE runs alone with a durable journal. A pending CREATE needs reconciliation. |
| Get a workbook for a CSV list | [SQL lookup](copilot.md) | Register the reviewed SELECT and local CSV. Confirm matched and missing counts using synthetic text IDs first. |
| Let Copilot review a result | [Connection and sharing checks](copilot.md) | Start with a summary. A verified private Edge chat can receive a separately approved subset of CSV columns within a row cap. Teams returns summaries only. |
| Record a Windows task | [Browser and desktop](runner.md#browser-and-desktop) | Use a disposable window. Check focus, display scaling and Stop before any real action. |

## What changed since beta 3

- **Beta 4** added connection setup in Studio, synthetic file verification and restricted CSV return. Three separate choices govern sharing. Verify the destination, register allowed columns and a row limit, then opt in for this request. Upload itself can expose the data. Keep it off unless explicitly authorized. Recheck controls after an upgrade.
- **Beta 5** added disk-backed left, inner, missing and changes reports. Queueing records secondary input fingerprints and folder membership. A change before execution stops the job. Mixed SQL scripts can use tested groups of independent reads between serialized CREATE stages.
- **Beta 6** added reusable locations, pins, draft recovery, nested conditions, a flow outline and progress feedback. Conflicting edits open recovered drafts as copies.
- **RC 1** added calendar exclusions, multiple prerequisites and the isolated health check. It fixes navigation changing under a click, a startup recovery race, missing empty-result headers, JSON type comparisons and retry eligibility after task edits. Large-file registration releases the coordinator lock while hashing and rechecks the task before saving.

## Local checks

A synthetic left join used 100,000 consecutive eight-digit text IDs and 50,000 reference rows with the even IDs in reverse order. Every output row was checked for ID, source value, ordering and the matched or blank value. The Linux process took 7.47 seconds for the join and peaked at 20.73 MiB of resident memory. File size, disk speed, validation and endpoint protection can change this substantially.

For regression testing, use `python tools/validate.py chromium` on Linux or the Windows commands below. The tests cover a synthetic private chat, wrong destinations, dropped approvals, file tampering, cancelled requests, a changed task during registration, stale draft writes, calendar exclusions, group scheduling and SQL uncertainty. These fixtures never need your business data.

## Windows checks

These optional checks use synthetic fixtures. From the outer folder in Windows Command Prompt, run one block at a time. The browser matrix starts many local test windows. If the machine is under heavy load, use `python tools\validate.py --serial edge chrome` from the installed folder.

```cmd
cd AutoWeb
python tools\validate.py edge chrome
python tools\qualify.py --seconds 60
cd ..
```

For a longer coordinator check, keep an approved test PC awake and use a new report name. The file is created outside the managed installation. Ctrl+C stops the check.

```cmd
cd AutoWeb
python tools\qualify.py --hours 24 --report ..\windows-soak.json
cd ..
```

The health check uses a temporary workspace, polls Studio state and starts a synthetic Excel job immediately and every five minutes. It opens no browser or chat. It checks coordinator startup under 3 seconds, sampled working set below 100 MiB, average coordinator CPU below 1% of one core and polling gaps below 30 seconds. It also checks child completion. Browser and worker resource usage are separate. A short check can miss the CPU target due to startup activity. A successful short run still reports `windowsSoakPassed` as false.

The 120-second Linux check for this candidate measured 0.195 seconds to the first state response, 23.27 MiB peak sampled coordinator memory and 0.826% average CPU. These numbers describe one test machine and one synthetic report. Before stable release, complete the [Windows checklist](runner.md#windows-pilot-checklist), a 24-hour check with realistic schedules and an approved private Copilot pilot. Report only versions, test names, static error messages and synthetic metrics. Keep work URLs, SQL, chats, files and credentials private.

## Recovery

If validation fails, stop before live work. Verify the installed files against the published digest. If needed, follow [local rollback](distribution.md#updating-or-rolling-back) with the runner closed. Rollback restores managed program files. It cannot undo submitted queries, uploads or messages. Inspect those outcomes separately.
