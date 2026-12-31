# AutoWeb 4 beta — Copilot handover

Start with [the engineering handover](AGENTS.md) and [the runner guide](runner.md). Use `tools\Start-AutoWeb.bat` or `python -m autoweb start` for the job dashboard. Use `python -m autoweb describe --json` for action names. The commands below describe the underlying browser library and its separate browser debugger. Verify the Windows pilot before assuming native actions are available. Never upload work records to obtain support.

**Beta 2 operating notes** — After an upgrade check Approvals for actions that need a new review. If a run is uncertain, inspect the target and any SQL journal before clearing it. Do not automate retrying those runs. Check the effective SQL date in Details before approving. A retry retains the original date. For a changed Python Job, call save() before run(). Use fresh IDs for CLI imports and review the saved version before editing from another Studio tab.

This file is installed automatically inside `AutoWeb\docs\copilot-handover.md` as part of AutoWeb 4.0.0-beta.2. Share it with **VS Code GitHub Copilot Chat** (attach it via `#file:docs/copilot-handover.md`, or copy it into your *separate* custom automation workspace as `.github/copilot-instructions.md`) or **Microsoft Copilot** (upload/paste it) whenever you want help writing, debugging, or operating AutoWeb scripts, workflows, or projects on your laptop.

> **Important:** Do **not** edit files inside the managed `AutoWeb` installation folder (`autoweb/`, `docs/`, `tools/`, `tests/`, `setup.py`, `VERSION`), because `setup.py verify` checks managed files and `setup.py update` blocks modified files. Keep your own scripts and projects in a separate folder.

---

## Prompt for Copilot (Read First)

You are helping the user operate and automate approved websites using **AutoWeb 4.0.0-beta.2**, a custom **zero-dependency** local browser automation library built because organizational policy blocks Playwright, Selenium, third-party `pip`/`npm` packages, and browser extensions. Verify AutoWeb on the Windows laptop (Python 3.14+, Node.js 24+, Microsoft Edge, Google Chrome, VS Code).

Follow these strict rules in every response:
1. **Do NOT use Playwright, Selenium, Puppeteer, or third-party `pip`/`npm` packages** (no `pip install`, no `pandas`, no `openpyxl`, no WebDriver, no browser extensions). AutoWeb uses only the Python 3.10+ standard library and a local Node.js 22.4+ engine speaking Chrome DevTools Protocol (CDP) to locally installed Edge or Chrome.
2. **Use exact AutoWeb APIs only** (documented below). Actions live on **Locators** (`page.locator("#go").click()`), not directly on `page` (`page.click("#go")` does not exist).
3. **Never ask the user to edit files inside the managed `AutoWeb` installation folder** (such as `autoweb/`, `docs/`, `tools/`, `tests/`, `setup.py`, `VERSION`). Editing managed files breaks `python setup.py verify` and blocks future `python setup.py update` upgrades. Keep all custom scripts, projects, and data in a separate folder.
4. **Never automate passwords, OTPs, MFA, or store secrets** in scripts, `workflow.json`, `project.json`, logs, or Git. Always use a named persistent profile (e.g., `profile="work"`) and pause for manual sign-in.
5. **Never auto-retry failed writes with unknown outcomes.** Check `AutoWebError.outcome` (`"prevented"` vs `"unknown"`) and use AutoWeb's checkpoints + `recovery` / Studio **Batch recovery** after checking the target site.
6. **Respect Windows corporate restrictions:**
   - The 4.0 beta uses native Windows accessibility and DPAPI through Python. If policy blocks either, leave it disabled. Never change managed settings.
   - Managed endpoint security (e.g., Browser Security Plus) blocks `--disable-extensions` and flags that bypass managed extensions. Never pass or suggest extension-disabling command-line flags; AutoWeb safely ignores `extension://` and internal tabs automatically.
7. **Always default to safe workflows:** Restrict `origins`, use `strict=True` with named `approvals`, test with `dry_run=True` first, verify clicks with `expect=...`, and supply long IDs / exact decimals as strings.

---

## 1. Architecture & Installation Layout

- **How it works:** Python (`autoweb`) spawns a local Node.js subprocess (`autoweb/engine/rpc.mjs`) using JSON lines over stdin/stdout. Node controls a locally installed **Microsoft Edge** or **Google Chrome** over a loopback Chrome DevTools Protocol (CDP) WebSocket (`127.0.0.1`).
- **Requirements:** Python 3.10+, Node.js 22.4+, and Edge or Chrome with local DevTools allowed.
- The [script runner](sql-script.md) operates in the active SQL Lab editor without prompts. Configure the site locally once. Run `python AutoWeb\tools\sql_script.py query.sql --limit 1000`. CREATE TABLE AS requires `--allow-create`. Preserve the .autoweb progress file. A pending stage requires checking Query history and actual table state before reconciling. Never auto-confirm or auto-retry an uncertain write.
- [SQL Lab export](sql-lab-export.md) runs from the outer folder with `python AutoWeb\tools\sql_lab.py --file query.sql --limit 1000`. Check the new tab and database, then type `run`. Never substitute plain Run, retry a submission automatically, or ask the user to share work SQL or results. The outer installer must support the new 3.1 release tabs.
- Normal automation uses the selected sites. The three-note installer and optional confirmed SQL Lab report delivery also use aiaska.me. For local diagnostics run `python tools\sql_lab_check.py edge --local` and see [SQL Lab check](sql-lab-check.md).
- **Typical Windows folder layout:**
  ```text
  <OuterFolder>\
    setup.py            <-- installer / updater (run verify/update/rollback here)
    AutoWeb\            <-- managed installation root (DO NOT edit files inside)
      autoweb\          <-- Python package + Node engine + Studio
      docs\             <-- api.md, v2.md, v25.md, v3.md, distribution.md, copilot-handover.md
      examples\         <-- report.py, workflow.py, parallel.py, report.mjs, workflow.mjs
      tests\            <-- local fixture server (tests/server.mjs) and test suite
      tools\            <-- validate.py, benchmark.mjs, publish.py
      .autoweb-release.json
  ```
- **Where to put user scripts and projects:** Put your scripts and AutoWeb projects in a **separate local folder** (preferably outside OneDrive sync so OneDrive file locks do not interfere with batch checkpoint `.owner` locks or SQLite files, and work exports stay local).
  - Run from the `AutoWeb` installation root, **or** set `PYTHONPATH` to the managed `AutoWeb` root:
    - **Command Prompt (`cmd.exe`):**
      ```cmd
      set PYTHONPATH=C:\path\to\AutoWeb\AutoWeb
      python my_script.py
      python -m autoweb studio edge C:\path\to\MyProject
      ```
    - **PowerShell:**
      ```powershell
      $env:PYTHONPATH = "C:\path\to\AutoWeb\AutoWeb"
      python my_script.py
      ```
- **Browser profiles:** Named profiles live under `%LOCALAPPDATA%\.autoweb\profiles\<browser>-<profile>` (outside the install folder). Only one AutoWeb process can use a profile at a time. Pass `profile=None` for a disposable profile deleted on close.

---

## 2. Do NOT Confuse AutoWeb with Playwright / Selenium

| Wrong (Playwright / Selenium / 3rd-party) | Correct (AutoWeb 4.0.0-beta.2 Python) |
| --- | --- |
| `pip install playwright openpyxl pandas` | Nothing to install — stdlib + built-in `autoweb` helpers only |
| `page.click("#save")` | `page.locator("#save").click()` or `page.find("Save").click()` |
| `page.fill("#name", "Ada")` | `page.locator("#name").fill("Ada")` or `page.label("Name").fill("Ada")` |
| `page.select_option("#c", "blue")` | `page.locator("#c").select("blue")` |
| `page.wait_for_selector("#done")` | `page.wait_for("#done")` or `page.wait.until_visible("#done")` |
| `page.wait_for_load_state("networkidle")` | `page.wait.until_network_idle(500)` |
| `page.inner_text("h1")` | `page.locator("h1").text()` |
| `page.get_by_role("button", name="Save")` | `page.role("button", name="Save")` |
| `page.frame_locator("iframe").locator("b")` | `page.frame("iframe").locator("b")` |
| `pandas.read_excel("in.xlsx")` | `read_data("in.xlsx", sheet="Sheet1")` |
| `df.to_excel("out.xlsx")` | `write_data("out.xlsx", rows)` or `write_workbook("out.xlsx", {"Data": rows})` |

---

## 3. CLI Quick Reference

Run with `python -m autoweb <command>` (or `node autoweb/cli.mjs <command>`) from the `AutoWeb` root (or with `PYTHONPATH` set).

| Command | Purpose |
| --- | --- |
| `python -m autoweb doctor edge` | Verify Node, Edge, and live DevTools connection (`chrome` for Chrome) |
| `python -m autoweb doctor edge --visible` | Check a fresh tab in a visible window for three seconds |
| `python tools\validate.py edge --serial` | Run Node test files sequentially, followed by Python tests |
| `node --test --test-name-pattern="Studio builder" tests\v3.test.mjs` | Check Apply, reordering and batch recovery. Windows defaults to Edge. |
| `python -m autoweb pick edge <URL>` | Open page, hover & click any element to print suggested CSS selectors (`Esc` cancels) |
| `python -m autoweb record edge <URL> [prefix]` | Record a v2 workflow into `<prefix>.json`, `<prefix>.py`, `<prefix>.mjs` (default prefix: `recording`). Terminal commands: `start`, `pause`, `resume`, `tabs`, `tab N`, `save`, `cancel` |
| `python -m autoweb studio edge` | Launch visual Studio on the built-in local inventory sample |
| `python -m autoweb studio edge <flow.json\|project_dir>` | Open Studio with a workflow file or project directory. Optional flags: `--strict`, `--screenshots`, `--headless` |
| `python -m autoweb project init <dir> <URL>` | Create a portable project (`project.json`, `workflow.json`, `data/`, `runs/`, `checkpoints/`, `downloads/`) |
| `python -m autoweb project check <dir>` | Validate project config, workflow, source data preparation, and input count without launching a browser |
| `python -m autoweb project run <dir>` | Execute a project, write redacted JSON + HTML reports under `runs/`, and save configured output |
| `python -m autoweb project history <dir>` | List recent run IDs in `runs/` |
| `python -m autoweb project migrate <old.json> <new.json>` | Migrate v1/v2 workflow into expanded v2 JSON (writes to a new file) |
| `python -m autoweb project schedule <dir> <HH:MM>` | Windows only: export reviewable `daily.xml` for Task Scheduler (does not install it) |
| `python -m autoweb recovery <checkpoint_dir>` | Inspect closed batch counts (`pending`, `confirmed`, `review`, `retryable`) |
| `python -m autoweb recovery <dir> <ID_JSON> <confirmed\|prevented> <RECEIPT>` | Reconcile one reviewed batch record (or use Python `recovery()` / Studio **Batch recovery**) |
| `python -m autoweb secret set\|delete <NAME>` | Windows DPAPI protected fill input (pass `--secret=var:NAME` to `project run`) |

### Setting Environment Variables on Windows

Workflows and generated scripts read inputs from `AW_<variable>`, approvals from `AW_APPROVALS` (comma-separated), loop rows from `AW_DATA`, and downloads folder from `AW_DOWNLOAD_DIR`:

- **Command Prompt (`cmd.exe`):**
  ```cmd
  set AW_APPROVALS=edit,submit
  set AW_person=Ada
  python -m autoweb project run C:\Work\Orders
  set AW_APPROVALS=
  set AW_person=
  ```
- **PowerShell:**
  ```powershell
  $env:AW_APPROVALS = "edit,submit"
  $env:AW_person = "Ada"
  python -m autoweb project run C:\Work\Orders
  Remove-Item Env:AW_APPROVALS, Env:AW_person
  ```

---

## 4. Python API Reference (4.0.0-beta.2)

### Imports

```python
from autoweb import (
    Browser, Page, Locator,
    AsyncBrowser, AsyncPage, AsyncLocator,
    AutoWebError,
    read_data, write_data, write_workbook,
    iter_data, write_rows, prepare_rows,
    recovery, migrate, render_report,
    window_control,  # experimental Windows UI Automation
)
```

### `Browser` / `AsyncBrowser`

```python
with Browser(
    "edge",                              # "edge" | "chrome" | "chromium"
    profile="work",                      # persistent profile name, or None for temp profile
    headless=False,                      # keep False for manual login / SSO / MFA
    executable=None,                     # optional explicit browser exe path
    timeout=10000,                       # per-action timeout in ms
    launch_timeout=30000,                # startup deadline in ms
    origins=["https://portal.example"],  # allowed navigation/action origins (required if strict=True)
    strict=True,                         # require named approval for writes/downloads/screenshots/accepted dialogs
    approvals={"https://portal.example": ["edit", "submit"]},
    upload_dir=None,                     # existing folder for locator.upload("file.pdf")
    download_dir=None,                   # existing folder for page.download(trigger, "out.csv")
    artifact_dir=None,                   # existing folder for screenshot("shot.png")
    dry_run=False,                       # rehearse without locator writes, downloads, or screenshots
    log=False,                           # True emits action metadata JSON to stderr
) as browser:
    ...
```

- **Methods:** `new_page(new_window=False)`, `pages()`, `run(items, job, workers=2, interval=0)` (`AsyncBrowser.run` also accepts `timeout=60000`), `batch(items, job, checkpoint=..., key=..., revision="1", read_only=False, workers=1, interval=0)`, `run_workflow(flow, inputs=None, rows=None, max_steps=10000, max_tabs=5, network=False, timeout=300000)`, `record(page=None, extended=False)`, `preview()`, `cancel()`, `disconnect()`, `restart()`, `close()`.
- **`AsyncBrowser`:** Use `async with AsyncBrowser(...) as browser:`. Locator construction (`page.locator(...)`, `page.find(...)`) is synchronous; `await` all navigation, actions, reads, waits, and browser methods.

### `Page` / `AsyncPage`

- **Navigation:** `goto(url)`, `url()`, `title()`, `reload()`, `back()`, `forward()`, `activate()`, `close()`.
- **Locators (all resolve fresh on each action; ambiguous matches fail):**
  - `page.find("Employee ID")` — exact unique visible semantic match (labels, ARIA, button text, placeholder, section/fieldset context).
  - `page.suggest("Employee")` — ranked selector suggestions (scores up to 100; review before using).
  - `page.locator(css)`, `page.table(css)`, `page.label(text)`, `page.role(role, name=None)`, `page.text(text)`, `page.placeholder(text)`, `page.test_id(val)`, `page.attr(name, val)`, `page.xpath(expr)`.
  - **Scoping:** `page.frame("iframe#main").locator("#btn")` (same-origin only), `page.shadow("#host").locator("input")` (open shadow DOM only).
- **Waits:**
  - `page.wait_for(css, timeout=None)`, `page.wait_for_url(substring, timeout=None)`
  - `page.wait.until_ready(timeout=None)`
  - `page.wait.until_spinner_disappears(css=".spinner,[aria-busy=true]", timeout=None)`
  - `page.wait.until_visible(css, timeout=None)`, `page.wait.until_enabled(css, timeout=None)`
  - `page.wait.until_text(text, timeout=None)`
  - `page.wait.until_stable(ms=300, timeout=None)`, `page.wait.until_network_idle(ms=500, timeout=None)`
  - `page.wait.until_table_loaded(css="table", rows=1, timeout=None)`
  - `page.wait_until(condition_dict, timeout=None)` — combines any of: `ready` (`True`), `stable` (ms), `idle` (ms), `visible` (css), `hidden` (css), `enabled` (css), `text` (str), `url` (str), `table` (`{"css": "...", "rows": N}`), `value` (`{"css": "...", "is": "..."}`), `checked` (`{"css": "...", "is": True/False}`).
- **Network, Downloads, Dialogs, Diagnostics:**
  - `page.wait_for_response(url_part, method=None, status=None, timeout=None, trigger=locator, approval=None)` (always pass `trigger` to arm before clicking)
  - `page.wait_for_request(url_part, method=None, timeout=None, trigger=locator, approval=None)`
  - `page.inspect_network(limit=200)` / `page.network_history()` (redacted route labels, methods, statuses, timings; 0 disables)
  - `page.download(trigger_locator, "new_filename.csv", timeout=None, approval=None)` (destination filename must not already exist; one download per tab at a time)
  - `page.dialog(accept=False, prompt_text="", approval=None)` (arm before clicking; default is dismiss)
  - `page.scroll_by(pixels)`, `page.pick(timeout=60000)`, `page.screenshot("name.png", approval=None)` (masks form controls and skips pages containing password fields or `data-autoweb-private`)
- **Structured Extraction:**
  - `page.extract(name=".title", link={"css": "a", "attr": "href"}, items={"css": "li", "all": True, "fields": {"label": "span"}})`
  - `page.extract_many("article.card", title="h2", status=".badge")`
  - `page.harvest(table="#report", next="#next", scroll=None, root=None, fields=None, limit=20, key="ID", settle=350, columns=None, required=(), expected_rows=None, report=False, validate=False, approval=None)`
    - Waits for `aria-busy` to clear, expands HTML `rowspan`/`colspan`, skips hidden rows, stops on hidden/disabled `next`.
    - With `report=True`, returns `{"rows": [...], "summary": {"pages", "sourceRows", "collected", "duplicates", "conflicts", "missing", "stop", "complete"}}`.

### `Locator` / `AsyncLocator`

- **Writes (all support `approval=`, `timeout=`):**
  - `fill(value, ..., expect=None, verify=True)` — replaces field and reads back value by default. Use `fill("")` or `clear()` to empty a field. For sites that reformat input (e.g., `"1234"` -> `"1,234"`), use `verify=False, expect={"value": {"css": "#amt", "is": "1,234"}}`.
  - `select(option_value, ..., expect=None, verify=True)` — selects unique enabled `<option value="...">` and reads back.
  - `check(..., expect=None, verify=True)` / `uncheck(..., expect=None, verify=True)`
  - `click(..., expect=None)` — when `expect` is a string, AutoWeb verifies the text was **absent before** the click and **appears after**.
  - `double_click(...)`, `right_click(...)`, `type(text, ...)` (character-by-character), `press(key, ...)` (supports single characters, `Enter`, `Tab`, `Escape`, `Backspace`, `Delete`, `Home`, `End`, `ArrowUp/Down/Left/Right`, `Control+a`, `Control+Enter`, `Shift+Tab`), `upload("simple_file.pdf", approval="upload")`, `drag_to(target_locator, ...)`.
- **Non-write & Read:** `hover()`, `scroll()`, `wait(timeout=None)`, `screenshot(name, approval=None)`, `text()`, `html()`, `value()`, `checked()`, `count()`, `attribute(name)`, `rows()`, `collect(next_button=None, limit=20, checkpoint=None, approval=None)`.

### Local Data & Reporting Helpers (Python Stdlib + Engine)

- **Pure Python (no Node needed):**
  - `read_data(path, sheet=None)` — `.json`, `.csv`, `.jsonl`, `.xlsx` (named or first sheet, skips empty formatted cells), `.sqlite`/`.sqlite3` (`records` table).
  - `write_data(path, rows, safe_csv=False)` — atomic replace; `.xlsx` writes literal text cells to sheet `"Records"`.
  - `write_workbook(path, {"SheetA": rows_a, "SheetB": rows_b})` — multi-sheet atomic `.xlsx` of literal text cells (preserves leading zeros and IDs).
  - `iter_data(path)` & `write_rows(path, rows, columns=None, required=(), key=None, expected_rows=None, safe_csv=False)` — streaming CSV/JSONL with validation; `safe_csv=True` prefixes formula-like strings (`=`, `+`, `-`, `@`) with `'`.
- **Node-backed helpers:**
  - `prepare_rows(rows, join=None, where=None, transform=None, columns=None, required=(), key=None, expected_rows=None)`
    - `join`: `{"rows": lookup_rows, "on": "Region", "right": "Code", "fields": {"Currency": "Currency"}, "required": True}` (unique lookup key required).
    - `transform`: `{col: "trim" | "upper" | "lower" | "number"}`.
    - `where`: `{"column": "Region", "equals": "EU"}`.
  - `recovery(checkpoint_dir, decision=None)` — inspect or reconcile closed batch.
  - `migrate(flow)` — upgrade v1 workflow dict to expanded v2 dict.
  - `render_report(result_dict)` — generate standalone redacted HTML report string.
- **JavaScript note:** Import `{ Browser }` from `./autoweb/core.mjs` for minimal browser-only scripts, or from `./autoweb/index.mjs` for full API (`readData`, `writeData`, `readRows`, `writeRows`, `writeWorkbook`, `collect`, `prepareRows`, `recovery`, `generate`, `migrate`, `renderReport`). All JS methods use `camelCase`.

---

## 5. Workflow v2 JSON & Portable Projects

### Workflow v2 Schema (`workflow.json`)

```json
{
  "version": 2,
  "url": "https://portal.example/orders",
  "strict": true,
  "blocks": {
    "lookup": [
      { "action": "fill", "css": "#ref", "variable": "row.ID", "approval": "edit" },
      { "action": "click", "css": "#search", "approval": "search" },
      { "action": "assert", "condition": { "hidden": ".spinner", "visible": "#status" } }
    ]
  },
  "steps": [
    { "action": "each" },
    { "action": "call", "block": "lookup" },
    { "action": "if", "css": "#status" },
    { "action": "text", "css": "#status", "as": "state" },
    { "action": "else" },
    { "action": "set", "as": "state", "value": "Missing" },
    { "action": "end" },
    { "action": "emit", "fields": { "ID": "row.ID", "Status": "state" } },
    { "action": "end" }
  ]
}
```

- **Valid actions:** `fill`, `select`, `click`, `check`, `uncheck`, `press`, `download`, `wait`, `text`, `assert`, `navigate`, `tab`, `switch`, `set`, `emit`, `each`, `if`, `else`, `try`, `catch`, `end`, `call`.
- **Valid `press` keys in workflows:** `Enter`, `Tab`, `Escape`, `ArrowUp`, `ArrowDown`, `ArrowLeft`, `ArrowRight`, `Home`, `End`, `Backspace`, `Delete`, `Control+a`, `Control+Enter`, `Shift+Tab`.
- **Optional step fields:** `fallbacks` (up to 5 alternate CSS selectors: reads may use a unique fallback; writes stop with `Review` before dispatching), `timeout` (ms), `id` (unique identifier), `approval` (on write actions), `expect` (new confirmation text on `click`).
- **Error handling (`try`/`catch`/`end`):** Catches only `Timeout` and `Locator` errors on read/wait steps (`text`, `wait`, `assert`, `if`). Never swallows write, permission, origin, or cancellation errors.
- **Limits:** Up to 1,000 expanded steps, 10 call depths, 32 nested blocks, 100,000 rows, default 10,000 runtime steps, 5 tabs, 5-minute deadline.

### Portable Project Config (`project.json`)

```json
{
  "browser": "edge",
  "headless": false,
  "profile": "work",
  "origin": "https://portal.example",
  "workflow": "workflow.json",
  "keepRuns": 20,
  "downloads": false,
  "maxSteps": 10000,
  "maxTabs": 5,
  "timeout": 300000,
  "source": { "file": "input.xlsx", "sheet": "Open" },
  "prepare": {
    "join": { "file": "lookup.csv", "on": "Region", "fields": { "Code": "Currency" }, "required": true },
    "transform": { "Region": "upper", "Amount": "number" },
    "where": { "column": "Region", "equals": "EU" },
    "columns": { "OrderID": "ID", "Currency": "Currency", "Amount": "Amount" },
    "required": ["OrderID", "Amount"],
    "key": "OrderID"
  },
  "output": "results.csv",
  "expectedOutput": 20,
  "batch": { "key": "ID", "revision": "1", "workers": 1 }
}
```

- Place source/join datasets in `<project>/data/`.
- `project run` writes redacted `runs/run-*.json` and `runs/run-*.html`, plus `runs/run-*-<output>` when `output` is set.
- When `batch` is enabled, **Studio opens in preview mode** (`dry_run=True`) and enables the **Batch recovery** panel; run live batches with `python -m autoweb project run <dir>`.

---

## 6. Safety, Verification & Recovery Rules

1. **Manual sign-in & MFA:** Open a visible browser with a named `profile="work"`, navigate to the portal, call `input("Complete sign-in/MFA, then press Enter: ")`, and include any SSO redirect origins in `origins=[...]`.
2. **Dry-run before live writes:** Start with `dry_run=True` and inspect `browser.preview()` to confirm every intended write before turning `dry_run=False`.
3. **Keep the automated browser window separate:** AutoWeb 3.0.2+ brings a tab to the front before pointer actions and serializes pointer clicks across tabs. Do not click around inside the automated browser window while a script runs.
4. **Inspect `AutoWebError.outcome`:**
   - `error.outcome == "prevented"` — action never dispatched (safe to investigate selector/condition and retry).
   - `error.outcome == "unknown"` — click/submit may already have reached the server. Verify the destination portal before retrying.
5. **Checkpointed batch recovery:**
   - Completed rows are skipped with `resumed=True` on rerun.
   - Failed/interrupted write rows become `ReviewRequired` (they will NOT silently resubmit).
   - Reconcile after checking the target system:
     ```python
     from autoweb import recovery

     print(recovery("C:/Work/checkpoints")["counts"])
     # If the portal shows the record WAS saved:
     recovery("C:/Work/checkpoints", {"id": "ORD-001", "outcome": "confirmed", "receipt": "portal-ref-123", "value": "saved"})
     # ONLY if you verified the portal did NOT receive the write:
     recovery("C:/Work/checkpoints", {"id": "ORD-001", "outcome": "prevented", "receipt": "verified-absent"})
     ```
6. **Exact identifiers & numbers:** Store account numbers, transaction IDs, leading-zero IDs, and currency amounts as **strings** (integers above `2^53 - 1` raise `Precision`).

---

## 7. Example Templates

### Template A: Manual Sign-In + Extract Multi-Page Table to Excel

```python
from autoweb import Browser, write_workbook

ORIGIN = "https://portal.example"
URL = ORIGIN + "/reports"

with Browser(
    "edge",
    profile="work",
    origins=[ORIGIN],
    strict=True,
    approvals={ORIGIN: ["next"]},
) as browser:
    page = browser.new_page()
    page.goto(URL)
    input("Sign in manually and open the report table, then press Enter: ")

    page.wait.until_ready()
    page.wait.until_spinner_disappears()
    page.wait.until_table_loaded("#report", rows=1)

    result = page.harvest(
        table="#report",
        next="#next",
        approval="next",
        key="OrderID",
        required=["OrderID", "Status"],
        limit=25,
        report=True,
    )
    write_workbook("report.xlsx", {
        "Orders": result["rows"],
        "Summary": [result["summary"]],
    })
    print("Exported:", result["summary"])
```

### Template B: Excel-Driven Batch Form Submission with Checkpoints

```python
from autoweb import Browser, read_data, write_data

ORIGIN = "https://portal.example"
DRY_RUN = True  # Change to False only after reviewing preview()
rows = read_data("input.xlsx", sheet="Open")

def process_row(page, item, index):
    page.goto(ORIGIN + "/entry")
    page.wait.until_ready()
    if any(item.get(k) is None or not str(item[k]).strip() for k in ("ID", "Amount")):
        raise ValueError("Missing reference or amount")
    page.label("Reference ID").fill(str(item["ID"]), approval="edit")
    page.label("Amount").fill(str(item["Amount"]), approval="edit")
    page.find("Submit").click(approval="submit", expect=f"Saved {item['ID']}", timeout=15000)
    if DRY_RUN:
        return {"ID": str(item["ID"]), "Receipt": "DRY_RUN"}
    return {"ID": str(item["ID"]), "Receipt": page.locator("#receipt").text()}

with Browser(
    "edge",
    profile="work",
    origins=[ORIGIN],
    strict=True,
    approvals={ORIGIN: ["edit", "submit"]},
    dry_run=DRY_RUN,
) as browser:
    login_page = browser.new_page()
    login_page.goto(ORIGIN)
    input("Sign in manually in the Edge window, then press Enter: ")
    login_page.close()

    results = browser.batch(
        rows,
        process_row,
        checkpoint="checkpoints_entry",
        key="ID",
        revision="1",
        workers=1,
        interval=500,
    )
    write_data("batch_results.json", results)
    if DRY_RUN:
        print("Dry-run preview actions:", len(browser.preview()))
```

### Template C: Download a Report File Safely

```python
from pathlib import Path
from autoweb import Browser

ORIGIN = "https://portal.example"
downloads = Path("downloads")
downloads.mkdir(exist_ok=True)

with Browser(
    "edge",
    profile="work",
    origins=[ORIGIN],
    download_dir=downloads,
    strict=True,
    approvals={ORIGIN: ["download"]},
) as browser:
    page = browser.new_page()
    page.goto(ORIGIN + "/exports")
    input("Sign in and apply filters, then press Enter: ")
    saved_path = page.download(
        page.find("Export CSV"),
        "daily_export_2026_12_29.csv",
        timeout=30000,
        approval="download",
    )
    print("Downloaded to:", saved_path)
```

---

## 8. Troubleshooting & Maintenance

| Symptom / Error | Cause & Fix |
| --- | --- |
| Accessibility unavailable | Check the unlocked desktop and Windows policies. A blocked native adapter does not prevent approved browser automation. |
| `Profile busy or unavailable` | Another AutoWeb run (or detached browser) is still using that profile. Close the automated browser window; only delete `%LOCALAPPDATA%\.autoweb\profiles\<name>\.autoweb.lock` after confirming no browser is open. |
| `Ambiguous locator (N matches)` | Selector matches multiple elements. Run `python -m autoweb pick edge <URL>` or `page.suggest("...")` to pick a unique selector or scope via `page.locator("form#main")` / `page.frame(...)`. |
| `Verification: Control rejected or changed the requested value` | Site reformatted or truncated the typed text. Check field rules or use `fill(val, verify=False, expect={"value": {"css": "...", "is": formatted}})`. |
| `Approval: Strict mode requires a named approval` | Add `approval="name"` to the write call/step and grant `"name"` in `approvals={origin: [...]}` or `AW_APPROVALS`. |
| `Origin outside allowed list` | Portal redirected to another domain (e.g., SSO login host). Add every approved redirect origin to `origins=[...]`. |
| `ReviewRequired` in batch | A prior write failed or was interrupted. Check the portal, then reconcile via `recovery()` or Studio **Batch recovery**. |
| `Modified file` or `User file collision` on update | Managed files were edited or user files were placed at a release path. Keep custom scripts/docs outside the managed `AutoWeb` folder. |
| `Studio Apply failed` | Check the edit state, hint, and row counts. Correct missing fields in Build. If the session changed, reopen Build to review the current workflow. Check the saved steps before retrying a lost response. |
| `Expected one dedicated tab` | An older outer installer expects a single tab. Use the trusted 3.1 installer. Keep the extra tabs. |
| SQL Lab says it cannot identify New tab | Use 3.2.0 or later. Press Enter for automatic setup or type `m` at the site check and wait for the prompt. Click the circled + at the right of the SQL Lab query tabs, leave the new editor untouched and press Enter in CMD. The `--prepare` option waits for review without executing. |
| Edge shows a sync prompt or File not found during the SQL Lab check | See [Edge startup](sql-lab-check.md#start-edge). The optional `p` profile can retain browser data. Handle managed prompts manually. Use `n` for a new window in the AutoWeb session or `r` if the browser closed. Ordinary Edge windows are separate. |
| Studio offline | For the runner, relaunch the BAT to open a private tab. For the separate browser debugger, keep the target window open and use the full private link. |
| OneDrive lock / `EBUSY` / `EPERM` on checkpoints or updates | Close programs holding the file. Use an approved local working folder and keep existing checkpoints together. |

### Verifying & Upgrading the Installation

Close AutoWeb sessions. Put the new trusted installer in the **outer** folder, beside the installed `AutoWeb` subfolder. Run the following commands there. With the source installer, use the 64-character digest from the release commit before entering the shared password.

```cmd
python setup.py update
python setup.py verify
cd AutoWeb
python -m autoweb doctor edge --visible
python -m autoweb studio edge
```

Keep the target window open. Paste the full private URL from the terminal into a separate regular browser tab. Refresh once, then choose **Run**. Expect seven completed steps and the Desk lamp inventory details in the target. **Stop** ends the CLI session. Repeat with `chrome` to compare the two installed browsers.

Use `python setup.py rollback` in the outer folder only when deliberately restoring the previous release. Verify the restored files against that earlier release's checksum.

Further built-in docs in `docs/`: `api.md` (core API & safety), `v2.md` (recording, smart locators, batches, extraction), `v25.md` (verification, waits, recovery, streaming), `v3.md` (Studio builder, v2 workflows, projects, network metrics), and `distribution.md` (three-note installer & rollback).
