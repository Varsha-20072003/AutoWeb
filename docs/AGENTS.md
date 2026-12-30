# AutoWeb 4 engineering handover

Start with VERSION, README and [the operating guide](runner.md). The Windows pilot is pending. This is a beta. The 3.2 browser workflow engine and same-tab SQL runner remain supported. Python 3.10+, Node.js 22.4+ and an approved local browser are the runtime requirements. No package install, hosted execution service, browser extension or elevated permissions.

## System map

| Component | Responsibility |
| --- | --- |
| autoweb/jobs/model.py | Version 1 job validation, action descriptions, offline preview and Python Job builder |
| autoweb/jobs/store.py | SQLite queue, reviewed revisions, inbox stability, calendar logic, transitions, retention |
| autoweb/jobs/runner.py | Workspace lock, child process supervision, pause and stop, CLI dispatch |
| autoweb/jobs/actions.py | Executes a single snapshot and writes receipts. Use synthetic data in unit tests |
| autoweb/jobs/desktop.py | Windows UI Automation COM, native file picker, focus guards, DPAPI |
| autoweb/jobs/tray.py | Interactive tray, sign-in preference and explicit hotkeys |
| autoweb/jobs/server.py and autoweb/dashboard | Authenticated local job Studio, template editor and capture |
| autoweb/studio | Existing interactive browser debugger with breakpoints and selector repair |
| autoweb/engine and autoweb/tools | Node browser, transport, policy, recorder, workflow versions 1 and 2, checkpoints |
| tools/sql_script.py and tools/sql_lab.mjs | SQL parsing, active Ace editor, scoped selection, Run confirmation and durable CREATE journal |
| setup.py and tools/publish.py | Standalone update, verification, rollback and AW2 three-note publication |

The launcher resolves paths from its own location. The coordinator holds an OS file lock and stores one tab-access token in a private workspace file while active. A second launch opens the running dashboard. Studio HTTP is IPv4 loopback only. Keep Host, Origin, content-type, size, authorization, CSP and no-store checks together. The browser fragment is stripped after sessionStorage capture. An open browser window is unnecessary for calendar and folder checks.

One process owns the queue. A worker must wait for its GO line while the parent sets up supervision. Windows uses a Job Object and Linux uses a separate process group. Only the coordinator calls recover after obtaining the instance lock. A full desktop session is required for Windows automation. Any new action with possible effects needs approval classification and a policy for uncertain outcomes.

## State, recovery and trust

- A job wraps a trigger, parameters, priority, timeout and ordered steps. Exported JSON contains no grants. Local SQLite state contains job versions and private settings. Protect it with the same access controls as the input data.
- Queued jobs sort by descending priority and arrival time. A missing approval creates a review instead. Exact-revision approval covers the normalized job, primary file SHA-256, runner version, interpreter and Python version. Changes to the definition cancel queued work and invalidate existing grants. File contents are rechecked while copying. A hash identifies bytes, it does not prove that code is benign.
- A run becomes running only in a serialized SQLite transaction. One live worker may claim work. The timeline records the beginning and end of each visited step. An unconfirmed write or interrupted worker holds subsequent runs of that job until a human verifies the outcome. Other jobs can continue. A resolved run is never marked successful automatically. Verify SQL Lab history and the CREATE journal separately.
- Job state is distinct from browser batch checkpoints. Browser project checkpoints support record-level reconciliation. SQL jobs maintain a stable file under Jobs for the effective query, site, browser and selected context. Never delete receipt files to force a repeat.
- SQL and Python inputs must remain on approved storage. Python isolated mode still allows arbitrary actions under the user account. No credentials, MFA handling, endpoint protection exceptions, unrestricted external delivery or automatic execution of model replies. Keep approvals outside imported definitions.

## Extending and testing

1. Add an action and editable field names to ACTIONS. Specify validation, execution permissions, supported types, recovery and any new metadata. Add a matching executor branch and update dashboard controls for typed fields.
2. Update the template list and this handover. Use the same implementation from the visual editor and Python. For JavaScript use queueJob on a registered ID. Use describe --json to see the current action list.
3. Add positive, denied, changed-input, cancellation and crash tests. Use temporary AUTOWEB_HOME directories. No real portal, production database, credentials or external upload belongs in CI.
4. Run the full validation command in the operating guide. The dashboard test uses a temporary local server and a disposable headless browser. Browser and SQL tests run against local fixtures. A skipped Windows test is outstanding evidence.
5. Review the staged file list. The root AGENTS.md stays in Git for repository tools. The installer includes this guide under docs to stay compatible with the existing path allowlist. See [distribution](distribution.md). Keep the managed installation separate from user jobs.

## Roadmap and release gate

Before stable, run the Windows matrix in the operating guide and a 24-hour soak, verify memory and cold-start targets, and confirm the supported Copilot UI on an approved test account. Test alternative DPI, window positions, sleep, sign-in and endpoint policies. Prioritize verified native adapters over expanding coordinate replay. The next connectors need app-specific destination identity and receipt fixtures. Keep the local packet fallback available. Full-fidelity Excel formatting, arbitrary Python-to-visual conversion, background recording of keyboard input and unattended login are outside this beta.
