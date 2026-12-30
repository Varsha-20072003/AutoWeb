# AutoWeb API guide

See the [3.0 guide](v3.md) for the workflow engine, projects, Studio builder, network metrics and reports. See the [2.5 guide](v25.md) for verification, permissions, recovery and streaming. See [the v2 guide](v2.md) for smart locators, recording, Studio, resumable batches and extraction.

## Sessions

Use a named profile to retain local browser state, including authorized sign-ins. On Windows it lives under %LOCALAPPDATA%\.autoweb\profiles. Sign in manually in the dedicated window and complete MFA whenever requested. To wait for sign-in in a Python script, call input() after opening the page. Include all approved login redirect origins in origins. Never include a password or token in a URL, log, screenshot or project file.

A profile belongs to one running session. A second launch with the same profile fails. After a crash, remove a stale .autoweb.lock only after confirming that both the session and browser are closed. Set profile=None in Python or profile:null in JS to discard the profile on close. headless defaults to false. executable accepts a trusted explicit browser path. All timeouts and intervals are in milliseconds.

The startup deadline is 30000 ms by default. Set `launch_timeout` in Python or `launchTimeout` in JavaScript separately from the action timeout. A fresh tab has at least 15000 ms for its initial DevTools commands. Explicit workflow and step deadlines still apply.

Use pages() to attach to blank tabs and HTTP(S) pages permitted by the configured origins. Internal browser pages, extension URLs and targets with an empty URL are skipped. In JavaScript, `browser.pages({urlFilter: url => url.startsWith('https://example.com/')})` narrows the permitted set before attachment. Recheck the page origin before acting because tabs can navigate. new_page(new_window=True) or newPage({newWindow:true}) opens a separate window. Use activate(), close(), goto(url), back(), forward(), reload(), url() and title(). JS restart() returns a replacement browser. Python restart() reopens the same wrapper. Reacquire pages afterwards. disconnect() leaves a visible persistent browser open. Close it manually before reusing the profile.

## Actions

Use snake_case in Python and camelCase in JS. A locator resolves on every operation. Single-element actions fail on ambiguity. CSS includes standard browser pseudo-classes. Role matching covers explicit roles and common native controls with basic name matching, not the entire accessibility specification.

| Purpose | Python example |
| --- | --- |
| Locate | page.locator("#save"), page.xpath("//button"), page.text("Submit") |
| Accessible controls | page.label("Name"), page.role("button", name="Save"), page.placeholder("Search") |
| Attributes | page.test_id("save"), page.attr("name", "q") |
| Scope | page.frame("iframe").locator("button"), page.shadow("#host").locator("input") |
| Read | loc.text(), loc.html(), loc.attribute("href"), loc.value(), loc.count(), loc.checked() |
| Input | loc.fill("text"), loc.type("letters"), loc.clear(), loc.press("Enter") |
| Mouse | loc.click(), loc.double_click(), loc.right_click(), loc.hover(), loc.drag_to(target) |
| Forms | loc.select("option-value"), loc.check(), loc.uncheck(), loc.upload("file.txt") |
| Wait | page.wait_for("#loaded", timeout=5000), loc.wait(), page.wait_for_url("/done") |
| Scroll | loc.scroll(), page.scroll_by(500) |
| Diagnostics | page.suggest("save"), page.pick(), page.screenshot("page.png"), loc.screenshot("item.png") |

JS role takes an options object, e.g. page.role('button',{name:'Save'}). Frames must be same-origin and shadow roots open. The picker handles the top document. Review its suggestions and explicitly choose one. Keyboard input supports text insertion and common single keys. Drag uses pointer movement and requires both controls in view. Native OS dialogs, closed shadow roots and complex HTML5 drop payloads are outside this release.

Element waits retry lookups and transient navigation errors. Pointer actions check visibility, hit testing and stable bounds. Submitted commands are never replayed automatically. Use page.dialog(True, "response") before the trigger to accept the next JavaScript dialog. The default is dismiss.

## Coordination and results

Arm network waits before the click. In Python use the trigger parameter even for synchronous scripts.

```python
result = page.wait_for_response("/reports", method="GET", status=200,
                                trigger=page.text("Refresh"), timeout=15000)
rows = page.table("#report").collect(next_button=page.text("Next"), limit=10)
```

JS uses page.waitForResponse('/reports', {method:'GET',status:200,trigger:page.text('Refresh')}). waitForRequest works similarly without a status filter. URL matching uses a substring. Responses report method, HTTP status and elapsed ms. Network failures use status 0. Waits return no headers, bodies, cookies or full URLs. For sensitive submissions use an explicit approved click and wait for the resulting UI state.

table(css).rows() reads rectangular tables with unique headers. JS collect(table,{next,limit,checkpoint}) and Python collect support changing pages with a next button. A repeated identical page times out. Use finite loops for scroll-based lists. For CSV or JSON use read_data(path), write_data(path, rows) or JS readData and writeData. These explicit local data utilities write to the given paths. CSV values are literal. Treat untrusted cells as text before opening in spreadsheet applications.

browser.run(items, job, workers=2, interval=0) passes (page, item, index) to Python jobs. AsyncBrowser also accepts timeout per job. JS browser.run(items, job, {workers:2, interval:0, timeout:60000, signal}) passes a fourth AbortSignal argument. Each job has its own tab with a shared login. Use separate profiles for separate identities. Results preserve input order and contain ok plus value or error. Cancel stops further browser commands. User callbacks must cooperate with cancellation. Use close() afterwards. Save checkpoints for successful reads and check server state before resuming a write.

## Safety boundaries

- Use only trusted scripts and approved sites. The origin list is optional. It restricts explicit navigation, document requests on attached tabs and actions. It does not firewall subresources, new popups before attachment or arbitrary script code.
- Declare consequential actions by name. For example, configure approvals={"https://example.com":["submit"]} and call button.click(approval="submit"). In JS use button.click({approval:'submit'}). Missing grants raise Approval. An unmarked click is an ordinary click. AutoWeb cannot infer business impact.
- dry_run=True (JS dryRun:true) skips locator writes, downloads and screenshots. Inspect browser.preview() in Python or browser.preview in JS. Navigation, page scripts, user callbacks and explicit local data writes still run. Use a test system for end-to-end rehearsals.
- Python log=True emits action metadata to stderr. In JS pass log:console.log. No logging by default. Keep screenshots, exports and checkpoint files private.
- Set upload_dir, download_dir and artifact_dir to existing trusted directories. Use simple filenames. Upload requires approval named upload by default. Use page.download(trigger, "report.csv") to wait for completion. In JavaScript, use `{expectedUrl: url}` as the third argument to require an exact browser download URL before claiming the file. Enabling downloads applies to the browser session. Unclaimed files can remain under generated names. Screenshot and claimed download destinations cannot overwrite existing files.
- Profiles use a loopback DevTools port. Only run on a trusted local computer. Do not share profiles or expose the port.

## Experimental Windows integration

window_control("probe") or windowControl({action:'probe'}) checks Windows UI Automation through the native Windows COM adapter. Use find with an exact window title and an accessible control name. Only one matching visible document and one matching enabled, non-password control are accepted. invoke also requires approved=True. This adapter has no DOM or network access and is separate from Browser permissions. It cannot validate a site's origin. Verify the active window yourself before invoking a control. Use only where Windows policy permits accessibility automation. Windows validation is pending.


See [the job API and commands](runner.md) for the Python Job builder, queueJob, scheduling, desktop actions, and the action catalogue.
