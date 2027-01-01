# Copilot in AutoWeb Studio

For guided creation, background execution, missed runs and safe draft reviews, use the [5.0 everyday guide](everyday.md). Share the [designer master guide](Copilot-Designer.md) with the matching session instructions when requesting a new workflow. The existing registered-task protocol is separate.

Use an approved private Copilot conversation to choose among tasks saved on this PC. No model API, key, extension, pip package or PowerShell process is involved. Start with manual handoff. The Teams and Edge connectors are pilots. Studio’s **Connect a chat** form can store a private mapping and revoke it later. They need locally verified controls, a working sign-in and organizational permission. An enterprise label alone does not establish permission to share anything.

## Try a report without connecting any account

1. Start Studio. Choose **Home → Run sample** and wait for First report to finish.
2. Open **Copilot → Register task**. Choose First report, use the public name **sample** and leave the lookup input alias empty.
3. Choose **New request → Manual handoff**. Select sample. Leave sharing off and choose **Start request**.
4. Choose **Download instructions**. For an offline rehearsal, open the Markdown file and copy its single execute JSON object. For a real chat, review the document, share it, then send the prefix shown in Studio followed by your goal, for example “make my sample report”.
5. Choose **Review reply**, paste just the object and verify it. Open **View run** to find the result. Only a registered task can enter the queue. Each task can run once in a request, with five rounds at most.
6. Start a new request for the next task. Remove unused registrations. **Stop session** cancels its pending job and interrupts its active worker. Check interrupted runs in **Approvals** before taking further action.

Use **Review reply → Load a local JSON reply** to inspect a saved response before queueing it. A disconnected chat cannot silently switch to this path. Start a new manual request after inspecting any interrupted job.

The [base instructions](AutoWeb-Copilot-Instructions.md) contain the rules. Share the generated request document for the current request. It adds the request ID, task and input aliases, the lookup key and workbook name. Keep those names generic. Review the document before sharing. Do not share the local workspace, configuration or reports by default.

## Set up a CSV lookup once

In **Copilot → Build a SQL lookup** choose a name, a local CSV and the exact approved SQL Lab address, database, catalog and schema. Choose the ID column, output workbook name and batch size. The default is 100 IDs per batch. Replace the sample view and query with a locally reviewed SELECT. Only a single list of quoted numeric strings is substituted.

```sql
SELECT account_number, balance
FROM approved_view
WHERE account_number IN (:accounts)
```

Use a test CSV with an account_number header and synthetic values such as 001, 002, 001. Preserve IDs as text. Use a text key in SQL too. AutoWeb accepts 1–40 ASCII digits per ID and rejects blanks, signs and whitespace. It submits each unique key once, with up to 500 keys per batch and 100 batches per request. The generated script must fit 512 KiB. It selects the exact appended SQL for each stage and sets the SQL Lab limit to 1,000. This limit leaves room to detect duplicate results. Query cost is independent of the result limit.

Return exactly one row per matched key. Empty batches, changed columns, unexpected or duplicate keys stop the run. The workbook contains a summary and original-order data, including repeated IDs and explicit missing rows. The match and missing totals count unique IDs. Only the key from the input CSV and the SQL result fields are exported. Results and SQL history can contain sensitive data. Use approved storage for the workspace, browser profile, server history and backups.

Save and enable the task. Run it once locally and review both the CSV and SQL in **Approvals**. In Copilot register the task as **balance_lookup** with the public input alias **reports/x.csv**. That alias represents exactly the file bound to the saved job. It cannot browse the folder. New input bytes, a changed definition or a new release require fresh registration and may require approval. Register additional reports separately to allow follow-up rounds. A chat request cannot activate a downstream trigger.

## Test a private conversation

From the inner installed AutoWeb folder, run the following commands in CMD. Use a separate, approved synthetic test conversation. For Teams, pop it out in its own window. If local policy blocks the feature, continue with manual handoff.

```cmd
python -m autoweb copilot setup
python -m autoweb copilot check
```

Send the following in the test chat yourself before checking.

```text
AutoWeb check A. Reply with exactly AutoWeb check B
```

A check without a map reports candidate controls as booleans. It cannot prove identity, completion or delivery. No messages, screenshots or titles appear in the report. A missing capability means **stop and use manual mode**. A positive candidate is insufficient to enable automation.

### Local mapping for an approved pilot

A local maintainer must verify the control map against the installed client. Store it as chat.json outside the managed installation. Never import one from a chat response. The following placeholders illustrate the shape. They are not selectors for a real tenant.

```json
{
  "connector": "teams",
  "app": "C:\\Approved\\ms-teams.exe",
  "title": "Exact Copilot pop-out title",
  "private": true,
  "account": "Exact signed-in account label",
  "thread": "Unique private conversation label",
  "controls": {
    "identity": "account-id",
    "conversation": "private-conversation-id",
    "human": "latest-sent-message-id",
    "assistant": "latest-assistant-body-id",
    "complete": "finished-reply-id",
    "composer": "empty-value-field-id",
    "send": "send-button-id",
    "attachment": "existing-draft-attachment-id"
  }
}
```

Use distinct Windows UI Automation IDs without a leading hash. Verify each role independently. The human control must show the latest confirmed outgoing message. The assistant control must show only the latest Copilot body. The completion marker must appear only for a finished reply. The attachment control identifies a pending attachment, never the attach button. The composer needs Value support and the button needs Invoke support. A generic chat header, common message ID, unverified sender, missing completion signal or rich editor without Value support is unsuitable. No coordinate fallback is used.

For an approved **web** pilot, replace connector with web and replace app and title with url containing the exact private HTTPS conversation URL. Use CSS selectors for the eight roles. AutoWeb opens the dedicated Edge profile copilot-chat. Sign in yourself. The approved page must expose unique selectors and a plain input or textarea. If approved sign-in or reliable selectors are unavailable, use manual handoff. AutoWeb never silently changes the destination.

```cmd
python -m autoweb copilot setup --config ..\chat.json
python -m autoweb copilot check --connector teams
```

Only after verifying the account and chat, use this optional command if authorized to send a synthetic test message. It writes one random receipt to that private chat and checks that it appears as your latest sent message with an empty draft. Bring Teams to the foreground during the five-second countdown. Substitute web for teams in both checks when testing Edge.

```cmd
python -m autoweb copilot check --connector teams --verify-return
```

A verified receipt is valid for seven days on this exact map and release. Inspect the conversation and draft if the outcome is uncertain. Do not retry an unconfirmed send. Send the original synthetic check message again and leave the answer visible before starting a live session. Use **New request**, choose the verified connector and explicitly enable summary return if permitted. Wait for the verified status. Share the instructions with the first request, using the exact prefix in Studio. Keep the Teams window in the foreground for a send. A different conversation, incomplete reply, changed draft or missing receipt can prevent progress. An idle reply wait expires after 30 minutes.

A return includes the public alias, request ID, round, completion status, next round and optional lookup counts. The next reply can select another authorized task. Summary mode excludes raw SQL, file paths, report rows and attachments. Arbitrary scripts, model-generated SQL, direct desktop control and new workflows require separate human review outside the chat. Stored maps, approvals, jobs, file hashes and run history are local. Protect the workspace with normal user access controls.

## Optional CSV return to a private web chat

Keep file return off for normal use. Uploading a file already shares it, even if Send later fails. A column list cannot identify confidential values. Only use an approved test account and synthetic data until your Windows and organization checks have passed. Teams remains summary-only.

1. In **Connect a chat → Edge web chat**, map all eight roles and two additional selectors. Use **File input** for the unique upload control and **Latest sent filename** for the attachment on your latest confirmed outgoing message. The JSON keys are file and sentFile inside controls. Verify the draft attachment selector is absent before upload and displays exactly the uploaded filename afterward.
2. On an unlocked Windows pilot, send the synthetic check message. Only if authorized to upload a tiny synthetic CSV and send one message, run the following in the installed folder.

```cmd
python -m autoweb copilot check --connector web --verify-file
```

3. Check both receipt and attachmentsAllowed. The file test grants a seven-day capability for this map and version. A summary-only return test replaces that capability. Editing the mapping or disconnecting clears its receipt.
4. Register a task ending in CSV export or a single lookup. Expand **Optional CSV return policy**, choose a small set of approved column names and a hard row cap. Use a synthetic First report variant with region and amount and a CSV export for rehearsal.
5. Start a new verified web request. Confirm the recipient locally and opt in to the specific file return. The default is off, even with a tested map. Only a new CSV projection from this run is eligible. The input, original workbook, SQL and other columns stay local. AutoWeb checks the worker's output digest, the draft and the destination again, then requires both the message and filename to appear. An unknown outcome requires manual inspection.

Outputs must be under 8 MiB before projection, at most 2 MiB after projection, and at most 10,000 rows. The runner rejects excess rows instead of silently truncating them. Command line registration supports --columns region,amount --max-rows 100. Add --files followed by the selected aliases to a web start command with --summary. Never use work records for a capability test.

## Scripted control

Leave Studio running. Run commands from the installed folder. Register the example once after creating First report. Use a new request for each goal.

```cmd
python -m autoweb copilot register sample first-report
python -m autoweb copilot start --connector manual --tasks sample
python -m autoweb copilot status
python -m autoweb copilot submit ..\reply.json
python -m autoweb copilot stop
python -m autoweb copilot forget sample
```

The printed document path is private to this request. Save only the exact reply object to reply.json for manual submission. A live session polls its selected conversation automatically.

```python
from autoweb import CopilotSession

session = CopilotSession(connector="manual", workspace="daily_reports",
                         max_rounds=5, tasks=["sample"])
session.connect()
state = session.start()
print(state["instructions"])
```

For a verified Teams session choose connector="teams" and summary=True. A workspace name labels the request. The selected registered tasks define its permissions. Each request ends on a finish reply, task exhaustion, the round limit, a stop or an unresolved error. Check History after interruption. Pending actions are never replayed by reconnecting.
