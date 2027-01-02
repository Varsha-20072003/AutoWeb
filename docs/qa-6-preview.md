# AutoWeb 6.0.0-preview.1 | Qualification record

**Release status**. This is an integrated preview for a supervised pilot. The managed Windows machine, company SQL Lab, installed desktop Excel and private Teams conversation were unavailable in Cloud. Use synthetic inputs for the first tests. The [walkthrough](assistant.md) explains the changed navigation, recipe format, new actions and their limits.

## Local verification

The test environment used Linux, Chromium, Python 3.12.14 and Node 24.22.3. The browser suite uses temporary profiles and local fixtures. Live Windows results must be recorded separately.

- `python tools/validate.py chromium` connected to local DevTools and passed all 159 Node tests and 195 Python tests. One additional Python test was skipped because native UI Automation needs an interactive Windows session.
- A 315-second coordinator check alongside browser validation completed two synthetic workbooks. The initial run missed the startup and CPU targets at 3.454 seconds and 1.44% of one core. After combining Node detection and reusing SQLite connections within each coordinator thread, the repeat measured 0.954 seconds to first state, 0.366% of one core, 24.89 MiB peak sampled coordinator memory and a 2.54-second maximum polling gap. These measurements exclude browser and child process costs.
- A separate headless Chromium rehearsal followed the recipe form through saving, supervised execution, report preview and file download. The downloaded workbook matched the generated file byte for byte. The By group sheet reported North 36 and South 12. This automated rehearsal does not measure beginner completion time.
- An additional `python -S` run passed all 29 assistant and post-release tests with site packages disabled. Both APIs use the same recipe expansion. The local browser tests cover the six destinations, goal suggestion, input form, disabled save, search and Recovery. The Create page fit widths of 390, 768, 1024 and 1366 pixels in headless Chromium.
- A synthetic SQL transport returned two lookup results. An automatic second task processed the Excel Data sheet, kept the ID `001` intact and reported the one amount that changed from 100 to 80. The CSV export fixtures also exercise selected-text execution, LIMIT restoration, fresh downloads, denied controls and durable CREATE journals.
- A parallel rehearsal submitted 48 requests for 12 identical sets of local work. Four workers were active at the peak. All 12 distinct workbooks had total 48. Tests also cover out-of-order prerequisite completion, edited files, changed checkpoints, failure before baseline acceptance and a denied ambiguous Windows control.
- A disposable 5.0.0-preview.2 workspace with active tasks and pending work was upgraded. The old unstarted job was cancelled. The upgraded task required another successful supervised test before activation and completed through the JavaScript and Python APIs.

## Windows pilot

Exit the running coordinator before installing. Verify the exact package using the [Windows guide](https://github.com/Varsha-20072003/AutoWeb/blob/main/docs/start-here.md). A version change invalidates activation and approval receipts. Preserve a separate private backup before upgrading. Installer rollback restores managed files only. An older runner may not understand newer job actions. Keep older versions on separate workspaces.

From the outer folder run the following commands only on an approved test machine.

```cmd
cd AutoWeb
python tools\validate.py edge chrome
python tools\qualify.py --seconds 120
cd ..
```

1. Use Home → Check my computer. Test each browser mode independently. Handle managed prompts in that browser. Leave managed extensions and browser policies in place.
2. Complete the regional recipe with a stopwatch. Check for a first report in under five minutes. Inspect the chart, Summary, Data, By group and threshold formatting in desktop Excel. Retest after a recipe change.
3. Practice delay across sleep, restart, VPN outage, quiet hours and screen lock. Inspect Activity → Recovery for the correct report day. Verify no unexpected foreground launch and no duplicate submission after a held or uncertain run.
4. Record two disposable applications. Test a dialog switch, changed window size, 125% and 150% DPI, focus loss, duplicate titles, ambiguous controls, emergency stop and lock. Check that no action is sent to the wrong window.
5. Use an approved SQL test site. Start with one read-only sample, check selection, fresh CSV, expected LIMIT before and after, progress, context and a deliberate timeout. Verify history before any new attempt. Leave parallel groups off until the separate editor pilot succeeds.
6. On an approved private test conversation, verify destination identity, proposal scope, code review, one approved summary, a deliberate lost receipt, changed destination and Stop. Keep attachments manual for Teams. A lost receipt must never cause automatic resubmission.

For a stable release, keep an approved test laptop awake for the isolated 24-hour check. Pick an unused report filename.

```cmd
cd AutoWeb
python tools\qualify.py --hours 24 --report ..\windows-soak-6.json
cd ..
```

Require `windowsSoakPassed`, startup under 3 seconds, coordinator CPU below 1% of one core, sampled coordinator memory below 100 MiB and no 30-second polling gap. Record only synthetic metrics. See [operating checklist](runner.md#windows-pilot-checklist).
