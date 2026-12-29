"""Run from the installation root with python -m examples.report URL [edge|chrome|chromium]."""
import sys
from urllib.parse import urlsplit
from autoweb import Browser, write_data


def main(url, browser="edge"):
    parts = urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    with Browser(browser, profile="reports", origins=[origin]) as session:
        page = session.new_page()
        page.goto(url)
        input("Sign in if needed and open the report, then press Enter. ")
        page.wait_for("table")
        rows = page.table("table").collect(next_button=page.text("Next"), limit=10)
        write_data("report.json", rows)
        print(f"Saved {len(rows)} rows to report.json")


if __name__ == "__main__":
    main(*sys.argv[1:])
