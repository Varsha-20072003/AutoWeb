# AutoWeb 6.0.0-preview.1

**[Watch the 19-minute walkthrough](https://github.com/Varsha-20072003/AutoWeb/raw/refs/heads/tutorials/AutoWeb-6.mp4)** · [Chapters and practice files](https://github.com/Varsha-20072003/AutoWeb/tree/tutorials) · [Transcript](https://github.com/Varsha-20072003/AutoWeb/blob/tutorials/Transcript.md)

Follow the Windows setup, make a workbook in Studio, automate a local website with the recorder and Python, then try two Copilot workflows and plan a SQL Lab report. The video includes English narration and captions.

Drive a locally installed Chrome or Edge browser from Python or JavaScript. One Node.js engine speaks the Chrome DevTools Protocol. Python uses a local subprocess and JSON lines. No package manager, extension, browser download, driver or hosted automation service is required.

**[Start here on Windows](docs/start-here.md)** for a first install, updates and worked examples. Try [SQL to CSV](docs/start-here.md#a-run-a-sql-file-and-download-one-csv), [multi-stage scripts](docs/start-here.md#b-run-several-statements), [Python](docs/start-here.md#c-run-sql-from-python), [scheduled Excel reports](docs/start-here.md#d-schedule-an-excel-report-without-code) or [browser and Windows recording](docs/start-here.md#f-record-a-browser-or-windows-routine).

### Current three-note release

[AutoWeb 6.0.0-preview.1 · 157 files · release commit bdd9285](https://github.com/Varsha-20072003/AutoWeb/commit/bdd92852fa0aa6a8a980d53060a736087beedb2b)

**Trusted release SHA-256**

```text
e49869922a1c2ee17514ed0412102b18281945d3680863b57897336b8f7840b2
```

For an existing installation, finish running tasks and exit the runner. Use CMD in the outer folder containing `setup.py`. Run one command at a time and launch Studio only after verification succeeds.

```cmd
python setup.py update --sha256 e49869922a1c2ee17514ed0412102b18281945d3680863b57897336b8f7840b2
python setup.py verify --sha256 e49869922a1c2ee17514ed0412102b18281945d3680863b57897336b8f7840b2
AutoWeb\tools\Start-AutoWeb.bat
```

Keep your outer installer if it is version 3.1 or newer. For an older installer, replace just the outer [setup.py](https://github.com/Varsha-20072003/AutoWeb/blob/bdd92852fa0aa6a8a980d53060a736087beedb2b/setup.py). For a first install, follow the [installation steps](docs/start-here.md#1-update-or-install). The digest above identifies the published package at its release commit. Later documentation edits on `main` do not change that package.

## What's new in the 6.0 preview

**[Start with the five-minute assistant walkthrough](docs/assistant.md)**. Try **Home → Check my computer**, then **Create → Try a recipe**. The example produces an Excel report with a total of 48, a chart, highlighted amounts and grouped totals.

- **Create** suggests a starting point from a short description. Use Ctrl+K to find a tool. Combine recorded routines in a supervised draft or review a scoped proposal from Copilot.
- **Activity → Recovery** explains missed schedules, waits and unconfirmed outcomes. Match delayed reports by local reporting date and resume verified local transformations.
- **Reports** compares completed tables, checks output receipts, and saves local copies. New SQL options include typed date and integer parameters and business-day dates.
- [Version 3 recipes](examples/regional.recipe.json) support parameter forms, reusable step groups and named outputs. Studio, Python and JavaScript expand them to the existing version 2 execution format.

**Preview status**. After upgrading, re-test version 2 jobs, renew approvals and recheck private chat destinations. The [Windows release gates](docs/qa-6-preview.md) remain open.

## Background scheduling and recovery

Start at **Home → Guided setup → First report**. The [everyday guide](docs/everyday.md) walks through setting up a task, verifying it, recovering missed dates and making reports with Copilot.

- **Explore and Academy** give you searchable examples, practice lessons and local data previews.
- **Laptop schedules** can use silent execution, wait for a reachable site, ask before taking focus and recover a missed date. Existing version 1 jobs keep their approval model. Upgrade individual tasks in the builder.
- **Copilot Designer** turns a scoped reply into a draft for review. [Shareable master guide](docs/Copilot-Designer.md). The live Teams connector still needs a permitted Windows pilot.
- **Reports** include Excel charts, reconciliation checks, unusual row-count holds and optional status-only feedback. Local task backups restore as drafts.

This preview needs an authorized Windows pilot and 24-hour soak before production use.

## What changed in the 4.0 release candidate

Start with the [release walkthrough](docs/release-candidate.md). This package includes the work from betas 4–6. Windows and live private-chat qualification are still open.

- **Studio** adds a Library, pinned tasks, reusable locations, draft recovery, nested row-count conditions and a clickable flow outline.
- **Scheduling** can wait for multiple successful tasks and skip excluded dates. [Try the examples](docs/runner.md#scheduling-around-holidays-and-other-tasks).
- **Large reports** can match or compare tables using a disk index. A changed reference file or folder stops the job before its actions run.
- **SQL Lab** can run tested parallel SELECT groups separated by individually journaled CREATE stages.
- **Copilot** can return an explicitly approved CSV projection to a verified private Edge chat. Files stay local by default. Teams supports summaries. [Review the permissions](docs/copilot.md).

## What changed in beta 3

- [Copilot in Studio](docs/copilot.md) adds one-request permissions, a generated instructions document, manual JSON handoff and verified private chat pilots. Choose up to five rounds. Local jobs keep their existing approval checks.
- **Build a SQL lookup** matches text IDs from a local CSV using a reviewed SELECT and produces a reconciled Excel workbook. Report rows stay local by default.
- [Parallel SELECT groups](docs/sql-script.md#opt-in-parallel-select-groups) require a separate compatibility test. Normal SQL scripts keep their existing order.
- [Worker limits](docs/runner.md#working-with-saved-tasks), per-run stop controls, monthly scheduling and streaming Excel exports are available in Studio. No new packages are required.

## What changed in beta 2

- A failed check after an external action now puts that job on hold. Check what happened in the target application before resolving it in **Approvals**.
- A locked or incompatible file no longer blocks the rest of an inbox. Expired reviews release the schedule. Recorders and workers take turns.
- **Schedule** shows the next calendar slot. Choose days with checkboxes. **History** searches recent runs and keeps outstanding decisions visible. Studio detects conflicting edits.
- SQL Lab checks the chosen database, catalog and schema again at Run. A retry keeps the original SQL date. Multi-file exports check every CSV name before starting.
- The Windows recorder leaves maximized windows maximized. Replay waits for delayed named controls and stops if the pointer misses the chosen point.

**Updating from beta 1** — Finish active work, exit the runner and follow [the update guide](docs/distribution.md). Review pending executable and browser actions again after updating. The beta uses the same local workspace. No new packages are required.

## Getting started with AutoWeb 4

Open **tools → Start-AutoWeb.bat** in the installation and choose **Run sample**. Or run `python -m autoweb start` from the installed folder. Start with [the walkthrough](docs/runner.md). The Windows pilot and live work integrations still need verification.

- Schedule local jobs, process completed files, queue follow-up tasks and inspect receipts. Close the dashboard without stopping the runner.
- Create a task with the wizard, 15 templates, browser recorder, Windows control capture or Python. Review executable files and external actions in Approvals.
- Process CSV, TSV, JSON, JSONL, basic XLSX and SQLite data. Export one or all SQL SELECT results. The Copilot assistant templates prepare local handoffs.
- Use [the AI-agent guide](docs/AGENTS.md) for the execution model, trust boundaries and release checklist. No added pip or npm packages.

AutoWeb 4 keeps the 3.2 browser commands and the separate browser debugger. Before updating or rolling back, exit the runner from the tray or Studio Settings. Keep jobs and data outside the installation.

## SQL Lab export

The [3.2 script runner](docs/sql-script.md) uses one active SQL Lab editor, runs statements in order and exports the final SELECT. In the outer folder configure your approved site once with `python AutoWeb\tools\sql_script.py --configure`. Run `python AutoWeb\tools\sql_script.py query.sql --limit 1000` for reads. Use `--allow-create` only for reviewed CREATE TABLE AS stages. Confirmed CREATE stages have local resume records. The existing 3.1 installer works for this release.

Run one approved SELECT in a new query tab and save the fresh result as a local CSV. From the outer folder try `python AutoWeb\tools\sql_lab.py --sql "SELECT 1 AS demo" --limit 10`. Use `--file query.sql` for work queries. Review the [SQL Lab export guide](docs/sql-lab-export.md) for Edge sign-in, row limits, safety checks and repeat runs.

The [SQL Lab diagnostic](docs/sql-lab-check.md) checks editor, selection, row limit and export controls without submitting SQL. Run `python tools\sql_lab_check.py edge --local` from the installed folder for a local-only preview. Edge users can choose a dedicated profile and open SQL Lab in any window of that AutoWeb session.

## Fixes since 3.0.0

- Browser launch waits for the local DevTools connection and leaves startup tabs alone. Short file locks and connection refusals get bounded retries. Failed tab setup releases the session and closes any new tab it created.
- Studio recovers from interrupted status checks. Stop ends the CLI session and releases the local server. The [Copilot handover guide](docs/copilot-handover.md) includes a Windows walkthrough.
- The installer checks Windows filenames without a deprecated Python API, validates the release checksum format before asking for the notepad password, and keeps release files separate from diagnostics. [Upgrade an installed copy](docs/distribution.md#updating-from-302).
- When a background tab needs a click, AutoWeb activates it and checks the target again. Pointer actions take turns while independent reads can run concurrently.
- Missing write receipts now require review. A saved read-only job can fetch its result again.
- Page navigation handles URL fragments. Open notifications no longer keep an otherwise idle page waiting.
- Table extraction waits for `aria-busy` to clear, skips hidden rows and stops at hidden Next buttons.
- Form actions reject missing values, disabled controls and ambiguous option values. Downloads check for an existing file before clicking.
- Spreadsheet imports skip formatted empty Excel cells. Invalid exports leave the previous file intact. [See the upgrade notes](docs/v3.md#upgrading-to-302).

## New in 3.0

- Build and reorder steps in Studio. Use conditions, loops, named blocks, variables and error handling for reads.
- Run one workflow from JavaScript, Python or Studio. Record selected tabs, navigation, shortcuts and download links.
- Prepare spreadsheet data with filters, conversions and indexed joins. Investigate interrupted records in Batch recovery.
- Organize files in projects, inspect redacted network timings and export local HTML reports.
- On Windows, optionally protect fill inputs with DPAPI and export a daily Task Scheduler definition for review.

See the [3.0 walkthrough](docs/v3.md) for examples, measurements and limitations. For a small script, import Browser from `./autoweb/core.mjs`. Workflow execution and Studio stay unloaded until used. The v2.5 APIs and version 1 workflows remain supported.

## Safety and data features

- Cancel pending actions in Python and JavaScript. Verify form values and wait for a fresh confirmation after a click.
- Require named approvals with strict mode. Review omitted interactions and choose selector repairs in Studio.
- Inspect interrupted batches offline and reconcile individual records with a reference. Preview runs leave live checkpoints untouched.
- Check extraction totals, duplicates and missing values. Stream CSV and JSON Lines files and work with named Excel sheets.

Read the [2.5 guide](docs/v25.md) before upgrading. **Review any existing v2.0 checkpoints before starting a new batch.** The old format did not distinguish a rehearsal from a completed live run.

## Core features

- Record selected controls into editable JSON, Python and JavaScript. Entered values become variables.
- Locate named controls with `page.find("Employee ID")` and review ranked alternatives with `page.suggest("Employee")`.
- Resume batches by record ID, with explicit review of uncertain writes.
- Debug workflows in a local Studio with breakpoints, a timeline and optional screenshots.
- Extract nested records, paginated tables and virtual grids. Read and write basic XLSX and SQLite files.

See the [v2 walkthrough](docs/v2.md) for examples, limits and safety settings.

## Start on Windows

**No pip or npm packages are needed.** Your scripts can be entirely Python. The automation engine uses Node.js in the background.

| Component | Requirement |
| --- | --- |
| Python | Standard Python 3.10 or later |
| Node.js | 22.4 or later on PATH. Use an approved LTS release such as Node 24 |
| Browser | One installed Edge or Chrome with permission for local DevTools automation |

Python alone can run `read_data`, `write_data`, `iter_data`, `write_rows` and `write_workbook`. Basic XLSX files work without Microsoft Excel. Browser control, Studio, project commands, workflow helpers, `prepare_rows` and batch recovery use Node.js. No JavaScript authoring, WebDriver or browser extension is required.

**Offline ZIP** — Extract the entire archive, open Command Prompt in the folder containing `setup.py` and the `AutoWeb` subfolder and run these checks.

```powershell
python setup.py verify
python setup.py doctor
cd AutoWeb
python -m autoweb doctor edge
```

**Online installer** — Follow [Start here on Windows](docs/start-here.md) to install or update with the current digest. A Git checkout can run AutoWeb directly from its repository root. Keep Git operations separate from the installed copy. See [Distribution](docs/distribution.md) for note structure and local rollback.

Use `doctor chrome` for Google Chrome. Doctor opens a temporary headless profile and checks a fresh tab. Run `python -m autoweb doctor edge --visible` to test a visible window for three seconds. The optional Windows accessibility probe runs only when explicitly requested with `--accessibility` and uses native Windows UI Automation through Python. A managed browser may allow the DevTools UI while blocking programmatic control. If blocked, stop and check with your administrator.

## Try Studio

From the project root run `python -m autoweb studio edge`. Open the private address printed in the terminal in a separate browser window. Choose Build to edit the sample before running. Select step number 04 to add a breakpoint and choose Run. Step advances one action at a time. Ctrl+C closes Studio and its target browser.

## Try the local example

From the project root run `node tests/server.mjs` and copy the local URL it prints. In another terminal run one of these commands with that URL. The demo extracts two pages into report.json in the current directory. Stop the server with Ctrl+C.

```powershell
python -m examples.report URL edge
node examples/report.mjs URL chrome
```

To inspect a local page, run `node autoweb/cli.mjs pick edge URL`. Hover over a control, then click for suggested selectors or press Escape. Use a test page because some sites handle pointer events before the click.

## Python

Save your own script beside the autoweb directory. Replace the URL and selectors with your approved site's controls.

```python
from autoweb import Browser

with Browser("edge", profile="work", origins=["https://example.com"]) as browser:
    page = browser.new_page()
    page.goto("https://example.com")
    print(page.locator("h1").text())
```

AsyncBrowser supports the same actions. Locator construction is synchronous. Await navigation, reads, actions and browser methods. See [parallel reads with checkpoints](examples/parallel.py).

## JavaScript

```js
import { Browser } from './autoweb/index.mjs';

const browser = await Browser.launch({browser:'chrome', profile:'work', origins:['https://example.com']});
try {
  const page = await browser.newPage();
  await page.goto('https://example.com');
  console.log(await page.locator('h1').text());
} finally {
  await browser.close();
}
```

See the [API guide](docs/api.md) for authentication, waits, permissions, file handling, limits, and the experimental Windows adapter. The library never reads the notes during normal automation.

## Validation

Run from the root. Browser tests start local HTTP fixtures and use temporary profiles. Set AUTOWEB_BROWSER to edge, chrome or chromium to choose the installed browser. Defaults are Edge on Windows and Chromium elsewhere.

```powershell
python tools/validate.py edge chrome
```

Use `python tools/validate.py edge --serial` to run one Node test file at a time on a busy laptop. Use `python tools/validate.py chromium` on Linux or pass one installed browser name. Run `node tools/benchmark.mjs` to measure your machine.

To recheck only the [Studio builder on Windows](docs/v3.md#windows-checks-for-309), run `node --test --test-name-pattern="Studio builder" tests\v3.test.mjs` from the installed folder. The full validator reports Node and Python failures together after the browser check passes.

The original in-page demo is retained in tests/site as a regression fixture. It is independent of the automation engine.
