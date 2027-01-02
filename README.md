# AutoWeb 6 · Your first automation

[![Your first automation, a Windows walkthrough with Studio, Python and Copilot](cover.jpg)](https://github.com/Varsha-20072003/AutoWeb/raw/refs/heads/tutorials/AutoWeb-6.mp4)

**[Download the 19-minute MP4](https://github.com/Varsha-20072003/AutoWeb/raw/refs/heads/tutorials/AutoWeb-6.mp4)** · [Practice kit](https://github.com/Varsha-20072003/AutoWeb/raw/refs/heads/tutorials/AutoWeb-practice.zip) · [Transcript](Transcript.md) · [English captions](AutoWeb-6.en.srt)

Start with [the Windows guide and current installer commands](https://github.com/Varsha-20072003/AutoWeb/blob/main/docs/start-here.md). The lesson uses **6.0.0-preview.1**. Use the digest and commands from the guide for the version you are installing. For everyday use, launch `AutoWeb\tools\Start-AutoWeb.bat` from the outer folder.

The MP4 has spoken English, visible captions and embedded chapters. Save it locally and use a player that supports MP4 chapters, or seek to the times below. If GitHub shows a large-file message choose **Download raw file**. The subtitles are also available separately for tools that need an SRT file.

| Start | Follow along |
| --- | --- |
| 00:00 | Check Python, Node and your browser. Get setup.py, choose install or update, verify and launch. |
| 02:50 | Test a Studio recipe and check the workbook total of 48. |
| 05:43 | Read sales.csv, set weekdays at 09:30 and look up a tool with Ctrl+K. |
| 07:05 | Start the practice website, record a lookup, supply its input and run the Python version. |
| 10:18 | Prepare a scoped Copilot request, inspect a draft and try a code review. |
| 12:28 | Register a tested task, queue the supplied example and check the return packet. |
| 14:02 | Plan a query offline, review SQL Lab limits and set up a CSV lookup. |
| 16:24 | Handle sleep, offline periods, background work, Windows controls, recovery and backups. |

## Follow along on your laptop

Extract the [practice kit](https://github.com/Varsha-20072003/AutoWeb/raw/refs/heads/tutorials/AutoWeb-practice.zip) beside the outer `setup.py`. The [practice guide](practice/README.md) has the exact commands, expected results and a failure exercise. Only the practice site directory is served, on the loopback address. Choose a permitted test machine. Local reports work without a Copilot account.

### Copilot exercise 1 · Design a new task

In **Create → Copilot → New draft**, choose manual handoff. Start the request and download its instructions. Review the document before sharing it. With the current request prefix and document, try this prompt.

> Use only the built-in sample rows. Create a manual task named Grouped sales. Group by region, sum amount and export totals.xlsx. Do not add a script, upload or schedule. Return only the draft JSON for this request.

Choose **Review reply → Check proposal**. Follow the review, save and test sequence. Expect two grouped rows. Use the current request ID from your own session. The IDs in the recording belong to an expired practice workspace.

For a code review, share only approved copies of the [handover guide](https://github.com/Varsha-20072003/AutoWeb/blob/main/docs/copilot-handover.md) and [practice script](practice/shipment.py). Try this separate prompt.

> Explain the script one step at a time. What should happen if I replace the reference with 999? Show me how to test that failure without overwriting old results. Keep the loopback origin and reference as text. Do not add packages or upload data.

### Copilot exercise 2 · Run a reviewed task

Enable the tested **Grouped sales** task and register it with alias `sample`. The first workbook recipe contains a checkpoint and chart, so use the grouped task for registration. Start a new manual request with just that alias, one round and the status summary option. Download the new instructions and use their exact execute example to practice without a live chat. **Verify and queue** really starts the task. Inspect the workbook and the local packet before sharing. See [private chat verification](https://github.com/Varsha-20072003/AutoWeb/blob/main/docs/copilot.md) before using any automatic connection.

### SQL and Windows

[SQL examples and troubleshooting](https://github.com/Varsha-20072003/AutoWeb/blob/main/docs/start-here.md#everyday-examples) include the offline planning command, SELECT exports, multiple stages and the Python API. Review [recovery for multi-stage scripts](https://github.com/Varsha-20072003/AutoWeb/blob/main/docs/sql-script.md) before using any table creation. A supervised test can change real data. Reconcile an uncertain action in its destination before attempting it again.

This lesson combines screens captured from the running Studio and practice site in Chromium on Linux with illustrated Windows instructions. The recorder demonstration uses a temporary headless test browser. The Copilot replies are prepared examples submitted to Studio through manual handoff. The SQL plan ran offline. Live Teams, a corporate database, managed Edge and native Windows controls were outside this rehearsal. Keep workplace controls in place and use only approved sites, data and accounts.

English narration was synthesized locally using Kokoro. All examples use fictional data. See [SHA256SUMS](SHA256SUMS) for checksums of the lesson downloads. The installer digest is separate.
