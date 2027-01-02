# AutoWeb 6 preview | Everyday guide

**[AutoWeb 6 assistant and recipes](assistant.md)**. Use Ctrl+K to reach any page named below. Create includes Explore, Templates, Copilot and Record. Automations includes Schedule, Inbox and Library. Activity includes Approvals, History and Recovery. Windows and private chat integrations remain in preview.

**Begin with a practice report.** Open `AutoWeb\tools\Start-AutoWeb.bat` from the outer installation folder. Use **Home → Guided setup → First report → Get started → Open in builder**. No account, CSV, SQL Lab connection or Copilot chat is required. For installation, use the [Windows commands and verified checksum](https://github.com/Varsha-20072003/AutoWeb/blob/main/docs/start-here.md).

## Make your first report

1. In Actions, expand the grouping step. Choose **Preview rows to here**. Expect North 36 and South 12. This preview reads up to 100 local rows and runs only supported transformations. A sample cannot establish that a whole file passes validation.
2. Choose **Save task → Save for testing**. In Automations, click **Test → Queue supervised test**. It really runs. A test can write files, submit a query or interact with another application. Use disposable sample data.
3. Check **Activity** for a wait or **Approvals** for a decision. If a window is needed, choose **Start now** in Activity when you can give it your attention. The start permission lasts 30 seconds. You can postpone for 15 minutes.
4. Open **Reports → Preview** for a local sample, or **Details → Show folder** on Windows. The workbook should have a Summary sheet and two Data rows. Preview shows up to 20 rows and 25 shortened fields from a generated table up to 8 MiB. Use the local viewer for larger reports.
5. Enable it in **Automations**. A manual task waits for **Run**. To schedule it, edit the trigger, set your time, save, test the changed revision and enable it. Test runs do not start dependent tasks or send Teams feedback. Approved test actions can have real effects.

**Explore** searches actions and examples. **Academy** has ten lessons with a goal, expected outcome and recovery tip. **Library** holds drafts, locations and pins. **Connections** shows detected browsers and chat readiness. **Troubleshooting** collects failures and local diagnostics. Review diagnostic files before sharing.

## What happens while you are busy

| Laptop state | What to expect |
| --- | --- |
| Studio tab closed | Monitoring continues while the runner is active. Launch the same shortcut to return. Sign-in startup is optional under Settings and subject to Windows policy. |
| Asleep, off or signed out | No execution. The next active runner checks missed scheduled dates. The laptop does not wake itself. |
| Offline or VPN down | Local work can continue. Before launching a browser, the runner checks the configured destination with a TCP connection. Retries wait 1, 2, 5, 10 and then 30 minutes. Use **Activity → Check now** after reconnecting. A reachable port cannot prove sign-in or permission. A proxy may require a different check. |
| In a meeting | Choose **Settings → Working on this laptop → Change**. Set Do not disturb or quiet hours such as `22:00-07:00`. They mute new notifications and hold visible version 2 starts. Pause the queue to stop new launches of every type. Stop all interrupts active work and can leave effects to reconcile. |
| Locked | Tested local tasks can continue. Only explicitly allowed silent monitors and read-only SQL or lookup tasks are eligible for browser work while locked. Verify headless access under local policy with a synthetic read first. Visible work and supervised tests need an unlocked session. Desktop tasks stop on lock. |
| Heavy workload | Adaptive mode uses Windows CPU, available memory, activity and battery readings. Lightweight uses one worker. Performance uses your configured limits with memory, low battery and disk safeguards. The default ceiling is four workers. Shared profiles, SQL, desktop and same-task locks still apply. |

**Silent** requests a headless browser without a visible fallback. It cannot solve a login, native prompt or blocked policy. Complete approved sign-in in a visible session, then test the silent revision. **Assisted** and **Interactive** both ask before starting a task that can open a window or control the desktop. Python scripts require a visible-session approval because arbitrary Python can interact with your account. Windows notifications depend on an active tray, unlocked session and system settings.

### Recover a missed date

The default for new schedules is **Latest only**. A supervised retest of the same task keeps your existing calendar. If the laptop was off Monday through Wednesday, on Wednesday after the due time only Wednesday is automatic. **Schedule → Scheduled dates → Recover date** requests Monday or Tuesday separately. The other choices are a bounded automatic backlog (10 by default), ask on return, or skip. A deadline can expire a late run. A manually recovered date retains its original local date for SQL placeholders and output folders. If you see **uncertain**, verify the original application's history before clearing the hold. Recovery never confirms an earlier submission for you.

### Work with files, SQL and Windows

- **CSV to Excel**. Guided setup → Excel & CSV. Pick a small table, a label and a numeric amount. The workbook includes a total formula and a chart of the first 50 rows. Keep IDs as text. For large inputs use Stream or Match. Use Quality to check numeric fields, an ISO report date or an exact total. Mail creates a local unsent `.eml` draft. Attach any approved file yourself.
- **Watched folder**. Start with a dedicated test folder and one complete file. New tasks choose the newest matching file after it stabilizes. Choose Every new file, Ask or Combine if appropriate. A tested input is already consumed. Identical content is deduplicated. Resolve timestamp ties locally. Combine checks the entire matching set.
- **SQL Lab**. Guided setup → SQL Lab. Select a local file containing `SELECT 1 AS demo`, set the approved address, choose Edge and 10 rows, then test. Verify database, catalog, schema and selection in your allowed session. Follow the [SQL script guide](sql-script.md) for multi-stage scripts, changed context, limits, SELECT groups and CREATE journals. Never replay an uncertain query.
- **Lookup**. Copilot → Build a SQL lookup. Use an approved local SELECT with one `IN (:accounts)` and key column. Pin database, catalog, schema and URL. For recurring inputs use a dedicated watched CSV folder, a narrow pattern and the full ordered header. Choose **Allow approved CSV schema** on the lookup step and **Remember selected steps** at review. This permits new digit-only IDs under that rule. Header changes stop processing. The local workbook includes matched and missing results.
- **Record**. Use named controls and one exact target window. Test in a disposable app. Focus, title, lock, scaling and user activity can interrupt playback. Excel refresh sends Refresh All to the selected foreground workbook. Check that refresh completed before using it. A browser read may use a single unambiguous configured alternative selector. Check Details for alternatives used. Writes require explicit repair.

## Ask Copilot for a new workflow

1. Save authorized locations with neutral aliases in Library. In **Copilot → New draft**, choose only the aliases needed. Choose manual import first. Teams pickup requires an unlocked Windows session and a [verified private conversation](copilot.md).
2. Start the request and download its instructions. The session file includes the [master guide](Copilot-Designer.md), request ID, selected alias names, supported action fields and a JSON example. Check it before sharing. Start your message with the exact prefix shown in Studio. Then ask, for example, “Use three sample rows. Group by region, total amount and export a workbook every weekday at 09:00.”
3. In manual mode use **Review reply** to paste the JSON. The Teams pilot reads a matching completed reply from the verified conversation. A request accepts one proposal within 30 minutes. Inspect its resolved local steps, inputs and any SQL or Python source. Reject it or open a draft. Adopting code stores it locally. Python isolated mode still has your OS permissions.
4. Check timing, permissions and output, then test and enable. **Remember exact revision** only persists for selected steps when you choose **Remember selected steps**. Other steps can still require review for the whole run before it starts. A changed script needs a new supervised test. In Details for failed, uncertain or held work, **Ask Copilot for a revision** builds a separate request with action names, status and step number. It omits the error text and data. A repair opens a new draft.
5. **New request** is the separate existing mode for running approved registered tasks. Keep sharing local unless specifically authorized. For recurring status, select summary sharing on the task, test and enable it, then **Options → Link Teams**. Check the displayed account and chat. Linked tasks can send a fixed receipt, status and counts. Error help is a separate setting. No file is automatically sent to Teams. Preview and attach permitted reports manually. Check unconfirmed sends in the chat. They are never replayed automatically.

### Safeguards and backups

After five accepted production runs, a row-count change of at least 50% from the median of the last ten comparable reports triggers a hold by default. Adjust the threshold in Everyday settings. The check runs at supported output steps before subsequent delivery. Review the output and hash before accepting. If actions remain, acceptance retains the file locally and cancels the remainder. No automatic submission follows.

In Settings, select a private local backup folder outside the runner workspace. AutoWeb takes a snapshot once per active day and retains up to 14 daily and eight weekly points. **Preview restore** compares task definitions. Restore one or all to Library as drafts, re-enter omitted fields, verify every setting and test again. On a fresh workspace choose the folder containing the AutoWeb Backups directory and save preferences to rediscover up to 24 recent snapshots. Review the proposed differences before restoring. The snapshots contain readable local metadata including task names and paths. Keep them private. Inputs, scripts, results, accounts, chat maps, approvals and runtime receipts need separate approved storage. Keep the backup folder and local workspace protected.

## Use code alongside Studio

Run from the installed inner folder. Start the runner once. The following code saves and queues a supervised local test.

```python
from autoweb import Job

task = (Job("Weekly totals").policies(mode="silent", missed="latest", layout="weekly")
        .trigger("weekdays", time="09:00", days=[0])
        .step("sample").step("group", key="region", column="amount")
        .export_excel("totals.xlsx"))
task.save()
print(task.test_run())
```

Inspect the workbook in Reports. Enable it from Studio or run these commands in the inner folder.

```cmd
python -m autoweb jobs enable weekly-totals
python -m autoweb jobs missed
python -m autoweb jobs history
```

Python also offers `task.activate()`, `task.run()` and `CopilotSession(connector="manual").design()`. JavaScript exports `testJob(id)`, `activateJob(id)`, `queueJob(id)` and `missedJobs()`. The coordinator enforces the same review and resource checks.

## Upgrade and qualification

Older tasks, templates and the blank builder retain version 1 behavior. Choose **Add background and recovery settings** in the editor for the version 2 test gate and new options. Review old enabled tasks before leaving the laptop unattended. Re-register Copilot tasks after upgrading. Do not use an older coordinator with a workspace containing new task types.

Review the [current QA record](qa-6-preview.md). Rehearse the [Windows checks and 24-hour soak](release-candidate.md) on an authorized test PC. Include offline, lock, sleep, focus change, foreground Excel, quiet hours, Edge and Chrome headless operation, private Teams receipts and a restored draft. Use synthetic data. Keep unsupported integrations off if policy blocks them.
