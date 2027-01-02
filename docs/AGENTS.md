# AutoWeb 6 preview engineering handover

Start with VERSION, README and [the operating guide](runner.md). The Windows pilot is pending. This is a preview. Read [Everyday setup and recovery](everyday.md) first. The 3.2 browser workflow engine and same-tab SQL runner remain supported. Python 3.10+, Node.js 22.4+ and an approved local browser are the runtime requirements. No package install, hosted execution service, browser extension or elevated permissions.

## Version 6 changes

Read the [assistant walkthrough](assistant.md) and [qualification record](qa-6-preview.md) before extending this preview. These features share the existing runner. Jobs and browser flows are different formats.

- jobs/recipe.py expands an opt-in version 3 recipe to an inert version 2 job. Use the same compiler for Studio import, Python Job.from_recipe and JavaScript compileJob over stdin. Expand before validating and computing permission pins. Never treat form inputs as code, trust recipe-supplied grants or silently migrate registered definitions.
- jobs/reports.py owns the additive tables for date propagation, verified files, local checkpoints and comparison baselines. Use the report date of a scheduled occurrence or retry, keep each parent link unique and exclude trials and chat work from automatic dependencies. The collect step accepts data-only jobs. Its input hashes are verified before staging. Named outputs require their own digest. Local retries require unchanged bytes and approval. Checkpoint and delta have deliberately limited action lists. Do not add external effects to them.
- jobs/health.py checks capabilities using static messages. Test temporary browser modes separately. Leave browser and managed-profile settings unchanged. Desktop capture only accepts selected windows and explicit hotkeys. A read-only wait may accept a unique alternate control. Never apply that fallback to a write.
- dashboard/assistant.js groups navigation, local keyword suggestions, recipe forms and report tools. Preserve draft guards, keyboard access, HTML escaping and loopback authentication. Designer terminology is opt-in per request. Keep it out of diagnostics, packets and unrelated prompts. SQL progress events only carry a stage number and fixed phase.
- Run tests/test_assistant.py and tests/assistant.test.mjs with the full suite. Verify the sample file and Studio form stay consistent. The next pilot needs independent reproduction on an approved Windows machine before any stable claim.

## System map

| Component | Responsibility |
| --- | --- |
| autoweb/jobs/model.py | Version 1 and 2 job validation, action descriptions, offline preview and Python Job builder |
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
- Queued jobs sort by descending priority and arrival time. A missing approval creates a review instead. Exact-revision approval covers the normalized job, primary and secondary file SHA-256 values, runner version, interpreter and Python version. Changes to the definition cancel queued work and invalidate existing grants. File contents are rechecked while copying. A hash identifies bytes, it does not prove that code is benign.
- A run becomes running only in a serialized SQLite transaction. The runner reserves compatible resources in the same transaction as the claim. The timeline records the beginning and end of each visited step. An unconfirmed write or interrupted worker holds subsequent runs of that job until a human verifies the outcome. Other jobs can continue. A resolved run is never marked successful automatically. Verify SQL Lab history and the CREATE journal separately.
- Job state is distinct from browser batch checkpoints. Browser project checkpoints support record-level reconciliation. SQL jobs maintain a stable file under Jobs for the effective query, site, browser and selected context. Never delete receipt files to force a repeat.
- SQL and Python inputs must remain on approved storage. Python isolated mode still allows arbitrary actions under the user account. No credentials, MFA handling, endpoint protection exceptions, unrestricted external delivery or automatic execution of model replies. Keep approvals outside imported definitions.

## Preview maintenance notes

- [Preview 2 QA record](qa-preview-2.md) covers the supported evidence and native pilot. Keep tests/test_postrelease.py in the validation matrix. Test rollback and reactivation on separate disposable workspaces.
- Store.recover retires unstarted v2 work under an obsolete runtime. Preserve uncertain holds, previously activated calendar anchors and feedback revocation. Never requeue an isolated report or a replaced occurrence through History.
- The site and feedback worker runs separately from the local scheduler. Keep site checks fresh at dispatch. Backup discovery must never transfer pruning ownership to a second workspace.

- Test the public and Studio paths together. The guided builder uses version 2 policies. Version 1 jobs keep existing activation behavior. Store.save disables changed version 2 jobs. Store.enable checks a local trial receipt before activation. Never import grants, quiet-hour overrides or chat permissions from a draft.
- jobs/everyday.py owns the occurrence ledger, ordered CSV schema and step grants. The most recent schedule can replace unstarted automatic slots. A manual recovery and a previously submitted action must be preserved. Keep retries tied to the original day.
- jobs/laptop.py gates connectivity, lock state, interactive start and resource pressure. Never fall back to a visible browser for a silent run. Keep managed extensions, sign-in and desktop safeguards intact. Rehearse Edge on Windows and run tools/qualify.py for 24 hours before a stable tag.
- jobs/designer.py receives scoped alias-only proposals. Only explicit adoption can store a reviewed script or inert local draft. Keep automatic execution limited to registered tasks. jobs/feedback.py sends fixed counts and status to a verified, explicitly linked private chat. An unconfirmed send cannot be replayed.
- jobs/quality.py isolates unusual reports before downstream actions. jobs/vault.py exports selected task metadata, never grants or input files. Restore to a new draft. Run tests/test_everyday.py alongside the complete validation suite.

## Release candidate maintenance notes

- Use [the release walkthrough](release-candidate.md) to rehearse changes. Keep tools/qualify.py isolated from the active workspace. Report Windows evidence separately from local headless tests.
- jobs/inputs.py binds the secondary file set and digests to the queue record. Recheck these on retry. Copy and verify the staged bytes before any job action. jobs/large.py indexes keys on disk and supports zero-row results. Test column names, leading zeroes, type changes and duplicates.
- jobs/returns.py verifies a result digest before projecting columns. A web file check replaces the current receipt. Keep Teams summary-only. A changed map, edited job, expired receipt or a Stop during hashing must prevent delivery. Keep the Copilot event key on cancelled rows to prevent retries outside the request.
- jobs/library.py stores drafts, pins and locations locally. A deleted draft must reject stale saves. Preserve task revisions, HTML escaping and keyboard focus during coordinator polling. Validate conditional paths in jobs/model.py before executing in jobs/actions.py.
- jobs/schedules.py calculates local slots and validates dependency graphs. Store.tick finds a complete set of successes. Store.queue rechecks those runs and links them to the dependent task under the same write transaction. Never promote chat runs into scheduled actions.
- tests/test_candidate.py covers these boundaries. Run the dashboard and SQL fixtures alongside it. Extend both the code and no-code paths when adding options.

## Beta 3 maintenance notes

- Read [the private chat guide](copilot.md). The Studio API and CopilotSession use jobs/copilot.py. The catalog maps public aliases to immutable local manual tasks. Keep execution envelopes separate from designer proposals. Never queue a model reply as a new task. Only an exact request, round and catalog entry can call Store.queue. A changed export name, SELECT, CSV byte or task version requires review. Never remove the original risk checks or start dependent jobs from chat.
- jobs/chat.py handles Windows UI Automation and the approved web fallback. Each connector needs a synthetic, pinned test and a verified return before automatic use. Preserve the explicit user opt-in to send, empty draft check, exact account, private thread, unique visible roles, stable completed message and receipt. Do not log raw chat text or serialize a control map into a shareable prompt.
- A worker run has a unique conversation event key. conversations stores only the latest state per request, task aliases and run receipts. A pending send becomes uncertain at restart. Never turn an interrupted conversation into a retry. The local launcher owns the connector thread. Keep Windows and browser calls outside the runner lock.
- jobs/capacity.py computes exclusive and shared resources. Keep the same-job, browser profile, SQL controller and desktop protections. Job classes and the total cap are independent. Tests in test_copilot.py exercise worker isolation and cancellation. A future executor must declare its resource keys before it is exposed.
- jobs/lookup.py accepts one locally registered SELECT with a numeric list placeholder. A scratch SQLite join restores the input order. Literal string reports use tools/sheets.py inside autoweb. Large streaming workbooks can exceed the small workbook reader's size guard. Do not promise a round trip through that reader.
- The SQL pilot requires exact results and identity per editor. See [SQL groups](sql-script.md#opt-in-parallel-select-groups). Keep CREATE serialized under its existing journal. Run the Windows pilot and local test chat before increasing privileges or enabling attachment delivery.

## Beta 2 maintenance notes

- The Studio API returns a definition fingerprint per ID in state.revisions. Save edits with the fingerprint held when editing began. New Studio definitions and CLI imports require an unused ID. Python Job.save remains an explicit registration or replacement. Job.run compares the prepared definition against the stored job.
- Keep the runner lock around recording and worker transitions. The browser communicator has a separate lock. Release the runner lock before closing the recorder. Hotkey capture uses one background thread at a time, with stale results discarded after Stop.
- Active run visibility is independent of the history cap. Terminal receipts can be pruned. Preserve original timestamps, event keys and retry ancestry for SQL date substitutions. Use static diagnostics only. Keep raw browser errors, report rows and SQL out of run messages.
- External effects remain relevant for the entire run. On a later failure, keep the job uncertain. A failed parser or disabled CREATE before any effects can fail normally. Keep the database context check and Run click inside one browser call.
- Start regression work with tests/test_runner_regressions.py, tests/test_dashboard.py and tests/sql_export.test.mjs. The Windows guard tests use simulated input. Run the native pilot separately before any claim of Windows compatibility.

## Extending and testing

1. Add an action and editable field names to ACTIONS. Specify validation, execution permissions, supported types, recovery and any new metadata. Add a matching executor branch and update dashboard controls for typed fields.
2. Update the template list and this handover. Use the same implementation from the visual editor and Python. For JavaScript use queueJob on a registered ID. Use describe --json to see the current action list.
3. Add positive, denied, changed-input, cancellation and crash tests. Use temporary AUTOWEB_HOME directories. No real portal, production database, credentials or external upload belongs in CI.
4. Run the full validation command in the operating guide. The dashboard test uses a temporary local server and a disposable headless browser. Browser and SQL tests run against local fixtures. A skipped Windows test is outstanding evidence.
5. Review the staged file list. The root AGENTS.md stays in Git for repository tools. The installer includes this guide under docs to stay compatible with the existing path allowlist. See [distribution](distribution.md). Keep the managed installation separate from user jobs.

## Note maintenance

The live notepads should contain one verified release and current instructions. Read [the publication checklist](distribution.md#maintainers) on every release. Keep the named installer tabs intact, remove only recognized superseded parts after complete verification, and replace obsolete guide text in place. Keep diagnostics and user tabs separate. The release commit is the source for the published digest. Link that commit from the README and [Windows guide](start-here.md) after publication.

## Roadmap and release gate

Before stable, run the Windows matrix in the operating guide and a 24-hour soak, verify memory and cold-start targets, and confirm the supported Copilot UI on an approved test account. Test alternative DPI, window positions, sleep, sign-in and endpoint policies. Prioritize verified native adapters over expanding coordinate replay. The next connectors need app-specific destination identity and receipt fixtures. Keep the local packet fallback available. Full-fidelity Excel formatting, arbitrary Python-to-visual conversion, background recording of keyboard input and unattended login are outside this release.
