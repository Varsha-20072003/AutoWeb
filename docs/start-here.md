# AutoWeb 6.0.0-preview.1 | Start here

**[Download the video lesson](https://github.com/Varsha-20072003/AutoWeb/raw/refs/heads/tutorials/AutoWeb-6.mp4)** · [Practice kit and chapter index](https://github.com/Varsha-20072003/AutoWeb/tree/tutorials) · [Read the transcript](https://github.com/Varsha-20072003/AutoWeb/blob/tutorials/Transcript.md)

Start at 00:00 for installation, 02:50 for the first workbook, 05:43 for a weekday schedule, 07:05 for a practice website and Python, 10:18 for Copilot drafts, 12:28 for a registered task, 14:02 for SQL Lab or 16:24 for background work and recovery. The video uses synthetic examples and prepared Copilot replies. Copy the installer commands from this page for the current release.

**Already installed?** Update once, verify, then launch Studio. For daily use, skip to [step 3](#3-launch-studio-any-day).

[Copilot and CSV lookups](#try-copilot) · [Parallel SELECTs](sql-script.md#opt-in-parallel-select-groups) · [One CSV](#a-run-a-sql-file-and-download-one-csv) · [Several statements](#b-run-several-statements) · [Python](#c-run-sql-from-python) · [Scheduled Excel](#d-schedule-an-excel-report-without-code) · [Watched files](#e-process-files-as-they-arrive) · [Record a routine](#f-record-a-browser-or-windows-routine) · [Troubleshooting](#g-find-a-problem)

**New to this preview?** Start with the [five-minute walkthrough](assistant.md). Choose Home → Check my computer, then Create → Try a recipe. Ctrl+K finds a tool at any time. Recheck the private connector and registered tasks after a version change. Use the Windows rehearsal before relying on scheduled reports.

**Release SHA-256**

```text
e49869922a1c2ee17514ed0412102b18281945d3680863b57897336b8f7840b2
```

Enter the shared notepad password only at the hidden password prompt. Compare the checksum above with the [release commit](https://github.com/Varsha-20072003/AutoWeb/commit/bdd92852fa0aa6a8a980d53060a736087beedb2b).

## 1. Update OR install

Use Windows Command Prompt (CMD). Open the **outer folder** that contains your standalone `setup.py`. The inner `AutoWeb` folder holds the installed program. Keep your own scripts outside that inner folder.

Use Python 3.10+, Node.js 22.4+ and an approved installed Edge or Chrome. No pip or npm packages are needed.

If you have the outer installer from 3.1 or newer, keep it. Otherwise copy this entire file into the outer folder as [setup.py](https://github.com/Varsha-20072003/AutoWeb/blob/bdd92852fa0aa6a8a980d53060a736087beedb2b/setup.py).

Finish active tasks and choose **Settings → Exit runner** or exit from the tray. Closing a Studio tab leaves the runner active.

If installed, run this command once.

```cmd
python setup.py update --sha256 e49869922a1c2ee17514ed0412102b18281945d3680863b57897336b8f7840b2
```

**First install only** — If there is no installation yet, use this command instead of update.

```cmd
python setup.py install --sha256 e49869922a1c2ee17514ed0412102b18281945d3680863b57897336b8f7840b2
```

## 2. Verify

```cmd
python setup.py verify --sha256 e49869922a1c2ee17514ed0412102b18281945d3680863b57897336b8f7840b2
```

Expect **157 verified files for AutoWeb 6.0.0-preview.1**. Stop if verification fails. After an upgrade, check Approvals for jobs that need a fresh review.

## 3. Launch Studio any day

```cmd
AutoWeb\tools\Start-AutoWeb.bat
```

You can also double-click `Start-AutoWeb.bat` in the installed tools folder. Choose **Run sample** on an empty workspace. Otherwise use **Create → Templates → First report → Use template → Save task → Save and enable**, then **Automations → Run** on that report.

Open **Activity → History → Details → Show folder**. In `report.xlsx` the Data sheet should show North 36 and South 12. This example uses sample rows and needs no website.

For supervised practice, use **Home → Guided setup → First report**. Save for testing, choose Test in Automations, check Reports, then enable. Use **Schedule** for missed dates and **Activity** for offline or visible-start waits.

### If you upgraded from an earlier release

In **Automations**, test each version 2 task with a permitted input, review **Reports** and **Approvals**, then enable it again. Verify your Teams destination again before linking feedback. A task that was running during an interruption needs manual reconciliation. For a missed date use **Automations → Schedule → Recover date**. For a replacement PC, point **Settings → Change preferences** to the parent of your existing AutoWeb Backups folder, then choose **Preview restore**. See the [QA record and Windows test checklist](qa-6-preview.md).

## Try Copilot

For a new workflow, choose **New draft** and follow the [designer steps](everyday.md#ask-copilot-for-a-new-workflow). The walkthrough below uses an existing registered task.

Choose **Create → Copilot → Register task** and register First report as sample. Start a manual request, download the instructions and paste the exact execute object into **Review reply**. See [the Copilot guide](copilot.md) for a complete rehearsal, CSV lookup and private connector setup. Teams can send approved summaries. In the private Edge pilot, returning a limited CSV needs a separate file test, a task policy and your explicit choice on the request. Leave this off for the rehearsal.

From the outer folder, check Teams without sending any message.

```cmd
cd AutoWeb
python -m autoweb copilot setup
python -m autoweb copilot check
cd ..
```

## Where to go next

- [Try the Library, branches, schedules and local health checks](release-candidate.md). After updating, review Approvals and re-register any task whose version has changed.

- **Notepad 1 → SQL Lab Setup** has the scenario guide. **SQL Lab Check** is for diagnostics.
- **AutoWeb Releases 3.1** is the installer's fixed tab name in each of the three notes. It holds one part of the current release. Keep all three of those tabs intact. No copying or editing is needed.
- [Runner walkthrough](runner.md) · [Copilot handover](copilot-handover.md) · [Local rollback](distribution.md#updating-or-rolling-back)
- Keep work addresses, SQL, results and passwords in approved local storage. Use only permitted automation. Native Windows controls and your live sites still need local testing.

## Everyday examples

Each example starts in the outer folder in CMD. Choose the example you need. Running multiple examples against the same file can repeat a query.

**How it works** — Studio saves a task with a trigger and a list of steps. The runner can run independent tasks together. Choose Settings → Change limits to adjust parallel work. A direct SQL command runs immediately, even if the Studio queue is paused. Use one method at a time.

### A. Run a SQL file and download one CSV

1. Configure once. Paste the approved HTTPS SQL Lab page when asked. It must end in `/sqllab/` or `/sql-lab/`. Use the dedicated AutoWeb browser profile. Complete any required sign-in or browser prompts yourself.

```cmd
python AutoWeb\tools\sql_script.py --configure
```

2. Create a small UTF-8 file next to the outer `setup.py`. In Notepad, choose All files when saving so the name stays `query.sql`.

```cmd
notepad query.sql
```

For a first test put just this line in the file.

```sql
SELECT 1 AS demo;
```

3. Check the stages offline. This does not submit SQL.

```cmd
python AutoWeb\tools\sql_script.py query.sql --plan
```

4. Run once in Edge. Look in the outer folder for a timestamped CSV with a demo column and the value 1.

```cmd
python AutoWeb\tools\sql_script.py query.sql --browser edge --limit 10
```

For an approved report in Chrome, choose a new filename for each run.

```cmd
python AutoWeb\tools\sql_script.py query.sql --browser chrome --limit 1000 --out report.csv
```

The runner selects only the statement it adds to the active SQL Lab editor. It checks Run selection and applies LIMIT for each stage. Leave the editor alone during the run. Your ordinary Edge window is separate. Use fully qualified table names and check the database context.

### B. Run several statements

Separate statements with semicolons. Without `--each`, only a final SELECT produces a CSV. This command exports each SELECT to a separate numbered file. For a two-SELECT file expect `results-1.csv` and `results-2.csv`.

```cmd
python AutoWeb\tools\sql_script.py query.sql --each --limit 10000 --out results.csv
```

Available limits are 10, 100, 1000, 10000, 100000, 1000000 and 2000000. A result limit does not cap database writes or data scanned.

**Table creation changes the database.** Only for approved CREATE TABLE AS SELECT stages, first check the offline plan. Run the second line only after reviewing every stage and the destination.

```cmd
python AutoWeb\tools\sql_script.py stages.sql --plan
```

```cmd
python AutoWeb\tools\sql_script.py stages.sql --allow-create --limit 1000
```

Keep the `.autoweb` checkpoint folder beside the script. Confirmed CREATE stages are skipped on a rerun. If a stage is pending or times out, check SQL Lab Query history and the actual table before doing anything else. A server query may still be running. See [safe recovery](sql-script.md#resume-safely).

### C. Run SQL from Python

After configuring the site, save this as `run_report.py` beside `setup.py` and `query.sql`. This example is for a read ending in SELECT.

```python
from AutoWeb.tools.sql_script import run_script

path = run_script("query.sql", browser="edge", limit=1000)
print("Saved", path)
```

```cmd
python run_report.py
```

### D. Schedule an Excel report without code

1. Launch Studio. In **Create → Templates → Daily SQL report**, choose **Use template**. Browse to your approved SQL file. Relative paths in Studio start in the workspace under Settings, which is separate from CMD's current folder.
2. Choose weekdays, time, browser and row limit. Confirm the SQL Lab URL and any database, catalog or schema checks. End with a SELECT.
3. Preview, save and enable. Try **Automations → Run** once. Check **Approvals → Review** and choose **Approve once** for the test.
4. Open **Activity → History → Details → Show folder** for `daily.xlsx`. A schedule requires the runner to stay active. An approved revision may need review again after the file, task or runtime changes. Use **Trust exact revision** only for reviewed recurring work you are allowed to automate.

### E. Process files as they arrive

- **SQL to CSV** — Choose **Copilot SQL assistant**, set the site and an approved folder for `*.sql`, then save and enable. Drop one file into that folder and check Approvals. The CSV and `Copilot.txt` stay local. Review before sharing anything.
- **Organize CSVs** — Choose **File organizer** with a dedicated `*.csv` folder. Try one sample file. It copies the input to `report.csv` in the run folder and keeps an archive copy. The original stays in place.
- Identical contents are handled once per watched task. Keep unrelated downloads out of watched folders. SQL and Python scripts must be at most 512 KiB. Only approve Python code you understand. It runs with your account permissions.

### F. Record a browser or Windows routine

- **Browser** — Open **Record**, select Edge or Chrome, enter the approved URL and choose **Open website**. Finish sign-in, click **Start recording**, perform a harmless action, then choose **Finish**. Review variables and steps before enabling. Finish or cancel recording to release the queue.
- **Windows** — Check Settings for the emergency shortcut. Open a disposable test window, then choose **Create → Record → List windows**. Select the exact window and choose **Start capture**. Hover over an enabled button and press **Ctrl+Alt+F8**. Choose **Finish and edit**. Review the target, add any Wait steps and test with harmless data. Keep window size and scaling unchanged for coordinate clicks.
- **Ctrl+Alt+F10** stops running work and pauses the queue when available. A stop cannot undo a submission. Respect managed browser and desktop policies.

### G. Find a problem

If a job waits, check Approvals, pause status, active recording, desktop lock and the run window. For **uncertain**, inspect the target application before resolving. A retry keeps the original SQL date. Start a fresh run for a new date.

For a browser check, use these commands from the outer folder. They return you to that folder.

```cmd
cd AutoWeb
python -m autoweb doctor edge
python -m autoweb doctor chrome
cd ..
```

For a local SQL Lab control check without submitting a query or sharing a report, run this separately.

```cmd
python AutoWeb\tools\sql_lab_check.py edge --local
```

For help from an AI assistant, start with `AutoWeb\docs\copilot-handover.md` and `AutoWeb\docs\runner.md`. Keep private links, work SQL, passwords and results out of shared notes and public issues.
