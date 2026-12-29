"""Run against the local server in tests/server.mjs."""
import sys
from urllib.parse import urlsplit
from autoweb import Browser

url, browser = sys.argv[1:]
parsed = urlsplit(url)
if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or parsed.username or parsed.password:
    raise ValueError("Pass the loopback URL printed by node tests/server.mjs")
origin = parsed.scheme + "://" + parsed.netloc
flow = {
    "version": 2, "url": url, "strict": True,
    "steps": [
        {"action": "fill", "css": "#name", "variable": "person", "approval": "edit"},
        {"action": "click", "css": "#go", "approval": "save", "expect": "Saved"},
        {"action": "text", "css": "#result", "as": "status"},
        {"action": "emit", "fields": {"Status": "status"}},
    ],
}
with Browser(browser, profile=None, headless=True, origins=[origin], strict=True,
             approvals={origin: ["edit", "save"]}) as session:
    result = session.run_workflow(flow, inputs={"person": "Example"})
    print(result["rows"])
