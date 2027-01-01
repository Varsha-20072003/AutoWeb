# AutoWeb 5.0.0-preview.2 | QA and release checklist

**Decision** — suitable for a controlled Windows pilot with synthetic data. Stable release remains gated on the Windows checks below. Use the [published installation guide](https://github.com/Varsha-20072003/AutoWeb/blob/main/docs/start-here.md) for the checksum. Keep the runner closed during installation or rollback.

## Changes that affect existing workflows

- After a runtime or release change, old unstarted version 2 work is cancelled. Check History, run a new supervised test and enable the task. Review the recorded outcome of any interrupted submission before resolving its hold. A new test of an unchanged task preserves the schedule and missed dates.
- A newer date can supersede an automatic run before it starts. Recover the old date from Schedule. History blocks a second retry path. A held report with subsequent steps stays local when reviewed. The remaining steps do not run.
- Site readiness is checked again after a minute in the queue. A slow connection check no longer blocks local schedules. Quiet hours and lock checks can invalidate a visible start permission. Return to Activity when ready.
- A Teams feedback link is bound to the verified conversation and task revision. Check both before linking. Drafts never authorize execution. If a return receipt is uncertain, review the actual conversation before any further action.
- A new workspace can discover snapshots by selecting the original backup folder in Settings. Restore into Library, review paths and missing fields, test, then enable. Separate workspaces keep their own cleanup indexes.

## Synthetic checks

| Check | Result |
| --- | --- |
| Linux, Chromium, Node 24.22.3, Python 3.12.14 | 157 Node tests and 183 Python tests passed. One native Windows test skipped. |
| Python 3.13.5 with site packages disabled | 73 selected compatibility, recovery and installer tests passed. This repeats part of the main suite. |
| 100,000-row local CSV left join | Verified every output value and original order, including leading zeroes, 50,000 matches and 50,000 missing references. The reference input was reversed. |
| Eight task IDs, four-worker limit | Eight supervised tests and 32 ordinary runs completed. Distinct output folders, correct rows and no concurrent claims for the same task. |
| 315-second isolated runner check | Two reports, 126 samples, 0.251 s to first response, 24.66 MiB peak sampled memory, 0.424% average CPU and 2.52 s longest gap. |

Performance measurements cover the coordinator on this Linux machine. Browser and worker usage are separate. The browser test uses a real headless Chromium process with a local page and simulated lock eligibility. Chat delivery tests use a fake conversation and a lost receipt. The tests do not access an enterprise account or production database.

The 17 regression cases in `tests/test_postrelease.py` cover queue races, retesting, backlog selection, duplicate approvals, privacy, held outputs, simulated connectivity loss, deadlines for visible starts, live headless reading and restoring after 60 simulated backup days. Existing tests cover the SQL editor, selection and limit checks, interrupted CREATE stages, isolated browser profiles, CSV safety, installer integrity and rollback.

## Before a stable release

From the outer folder in Windows Command Prompt, use an approved test workstation with synthetic data. Browser tests may open windows.

```cmd
cd AutoWeb
python tools\validate.py edge chrome
python tools\qualify.py --seconds 120
cd ..
```

1. Check **Home → Guided setup → First report**. Preview the grouping step, test and verify North 36 and South 12. Edit, retest, enable and check the tray. Confirm start at sign-in works only when explicitly enabled.
2. Rehearse sleep across a due time, no VPN, a stale preflight, a postponed start, quiet hours, screen lock and reconnect. Confirm a single newest report, correct original dates on recovery and no unexpected visible launch.
3. Use disposable windows for foreground Excel, DPI scaling, focus loss, keyboard activity, emergency stop and lock. Verify headless Edge and Chrome under local policy. Stop on a managed-browser restriction.
4. Use an approved test SQL Lab with a synthetic SELECT. Confirm exactly one selected query, expected limit, fresh CSV and no duplicate submission after interruption. Keep parallel groups disabled until the editor pilot passes.
5. On an approved private test conversation, verify identity, mapping, one proposal, one approved summary, changed destination, Stop and lost receipt. Do not attach work data. Check that no uncertain send repeats.
6. Verify restore with a second private test workspace. Confirm a missing or altered backup item is rejected and no approvals transfer.

For the long run keep the approved PC awake, choose an unused filename and separately rehearse realistic schedules. The automated check uses its own temporary workspace.

```cmd
cd AutoWeb
python tools\qualify.py --hours 24 --report ..\windows-soak.json
cd ..
```

Require `windowsSoakPassed`, cold startup under three seconds, average coordinator CPU below 1% of one core, peak sampled memory below 100 MiB and no polling gap of 30 seconds or more. Record the exact version, test names and synthetic metrics. Keep private files, SQL, chat content and credentials off shared notes and GitHub. See the [Windows pilot checklist](runner.md#windows-pilot-checklist) and [rollback guide](distribution.md#updating-or-rolling-back).
