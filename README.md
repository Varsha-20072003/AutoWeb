# AutoWeb 3.0.0

Drive a locally installed Chrome or Edge browser from Python or JavaScript. One Node.js engine speaks the Chrome DevTools Protocol. Python uses a local subprocess and JSON lines. No package manager, extension, browser download, driver or hosted automation service is required.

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

Use an approved machine with Node.js 22.4+ and Python 3.10+. JavaScript needs Python only for the installer and the optional XLSX and SQLite helpers. Run these commands in a new directory containing the trusted release copy of `setup.py`.

```powershell
python setup.py doctor
python setup.py install
python setup.py verify
cd AutoWeb
node autoweb/cli.mjs doctor edge
```

**Upgrading an installed copy** • Place the new pinned installer in the directory containing your AutoWeb folder. Run `python setup.py update` instead of install, then verify. Run Git operations separately in development checkouts.

The release installer prompts for the shared note password. It checks an embedded release digest before writing files. The **source** copy of setup.py requires a trusted digest supplied separately. See [Distribution](docs/distribution.md). If you already have a checkout, skip installation and run the final command in its root.

Use `doctor chrome` for Google Chrome. The probe launches a temporary headless profile and verifies a live connection. A managed browser may allow the DevTools UI while blocking programmatic control. If blocked, stop and check with your administrator.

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

Use `python tools/validate.py chromium` on Linux or pass one installed browser name. Run `node tools/benchmark.mjs` to measure your machine.

The original in-page demo is retained in tests/site as a regression fixture. It is independent of the automation engine.
