# Working on AutoWeb

Read [the installed engineering handover](docs/AGENTS.md) first. It describes the queue, job grants, desktop adapter, release process and remaining Windows checks. For browser API details see [Copilot handover](docs/copilot-handover.md).

Keep the runner dependency-free. Use synthetic fixtures for tests. Never commit queries, work URLs, browser state, credentials or captured business data. Never bypass managed browser, Windows or data handling policies. A failed submission with an uncertain outcome requires reconciliation before another attempt.

Run `python tools/validate.py chromium` on Linux or `python tools\validate.py edge chrome` on Windows. Publication is separate from testing and requires explicit authorization.
