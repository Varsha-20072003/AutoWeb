"""Run from the outer folder after starting the practice site. See the lesson guide."""
from datetime import datetime
from pathlib import Path
import sys

outer = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(outer / "AutoWeb"))
from autoweb import Browser, write_data

browser = sys.argv[1] if len(sys.argv) > 1 else "edge"
site = "http://127.0.0.1:8765"
reference = "007"

with Browser(browser, profile=None, origins=[site], headless=True) as session:
    page = session.new_page()
    page.goto(site + "/")
    page.locator("#ref").fill(reference)
    page.locator("#find").click()
    page.wait_for("#status")
    status = page.locator("#status").text()

if status != "Ready for pickup":
    raise SystemExit("Unexpected status. Check the practice site.")

stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
target = outer / f"shipment-{stamp}.json"
write_data(target, [{"reference": reference, "status": status}])
print(reference, status)
print("Saved", target.name)
