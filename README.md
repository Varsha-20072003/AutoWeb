# AutoWeb 0.1.0

Drive a locally installed Chrome or Edge browser from Python or JavaScript. One Node.js engine speaks the Chrome DevTools Protocol. Python uses a local subprocess and JSON lines. No package manager, extension, browser download, driver or hosted automation service is required.

## Start on Windows

Use an approved machine with Node.js 22.4+ and Python 3.10+. Python is optional for JavaScript users with an existing checkout. Run these commands in a new directory containing the trusted release copy of `setup.py`.

```powershell
python setup.py doctor
python setup.py install
python setup.py verify
cd AutoWeb
node autoweb/cli.mjs doctor edge
```

The release installer prompts for the shared note password. It checks an embedded release digest before writing files. The **source** copy of setup.py requires a trusted digest supplied separately. See [Distribution](docs/distribution.md). If you already have a checkout, skip installation and run the final command in its root.

Use `doctor chrome` for Google Chrome. The probe launches a temporary headless profile and verifies a live connection. A managed browser may allow the DevTools UI while blocking programmatic control. If blocked, stop and check with your administrator.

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
node --test tests/browser.test.mjs
python -m unittest discover -s tests -v
```

The original in-page demo is retained in tests/site as a regression fixture. It is independent of the automation engine.
