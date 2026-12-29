"""Run python -m examples.parallel URL [URL ...]. Resume successful reads by URL."""
import asyncio
from pathlib import Path
import sys
from autoweb import AsyncBrowser, read_data, write_data


async def main(urls):
    if not urls:
        raise SystemExit("Provide at least one approved URL")
    state = Path("titles.json")
    saved = read_data(state) if state.exists() else {}

    async def read_title(page, url, index):
        await page.goto(url)
        saved[url] = await page.title()
        write_data(state, saved)

    async with AsyncBrowser("edge", headless=True, origins=urls) as browser:
        results = await browser.run([u for u in urls if u not in saved], read_title, workers=2)
        print("Completed", sum(r["ok"] for r in results), "of", len(results))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
