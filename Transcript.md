# AutoWeb 6 preview 1 · Your first automation

English narration and timestamps for the [video and practice kit](README.md). Use the [Windows guide](https://github.com/Varsha-20072003/AutoWeb/blob/main/docs/start-here.md) for the current release commands.

## 00:00  Start here

**00:00 · Your first automation**

Welcome to AutoWeb. By the end of this lesson, you'll have a working Excel report, and you'll know how to check it before it runs on a schedule.

**00:09 · Pick a way to work**

We'll use Studio without code, run a Python script against a practice website, and give Copilot a specific task. Then we'll plan a SQL export, and handle missed runs.

**00:20 · Check your laptop**

On Windows, open Command Prompt. Type python --version. Then check Node the same way. You'll need Python 3.10 or later, Node 22.4 or later, and an approved Edge or Chrome installation.

**00:36 · Use approved software**

There's no pip or npm install for AutoWeb. If either command fails, check your organization's approved software list. If automation is blocked, ask your administrator. Leave security settings and managed extensions in place.

**00:52 · Make one outer folder**

Make a folder called AutoWeb in a permitted location. We'll call this the outer folder. Inside it, keep the installer and your own files. The installer creates a second AutoWeb folder for the program.

**01:05 · Find the right installer**

Open the AutoWeb repository on GitHub. Choose Start here on Windows. Take the setup file from the linked release. Use Download raw file, or save the raw Python source as setup.py.

**01:18 · Check the filename**

Turn on file name extensions in Explorer. Check that the file ends in .py, with no extra .txt. In the outer folder's address bar, type CMD and press Enter. Run the directory command to check your location.

**01:34 · Check the release identity**

Copy the complete command from the current guide. Its 64-character digest identifies the release. Compare it with the release commit on GitHub. The separate notepad password unlocks the three parts. Never enter your work password.

**01:50 · First install only**

On a new machine, run the install line. Enter the notepad password at the hidden prompt. Nothing appears as you type. The installer fetches all three parts and verifies the files. Leave the encoded release tabs untouched.

**02:05 · Already installed?**

If you've installed before, finish open work and exit the runner from Settings or the tray. Back up your workspace and scripts. Choose update instead of install. An outer installer from version 3.1 or later can use this command.

**02:20 · Verify before launching**

Run verify with the same digest. For this preview, look for 157 verified files. If verification fails, stop. Check the folder and version, and compare the digest again before doing anything else.

**02:35 · Launch the local website**

Now run the launcher from the outer folder, or double click Start-AutoWeb in the inner tools folder. This opens a local website called Studio. Keep its private address to yourself. You can use the same shortcut every morning.


## 02:50  Your first report

**02:50 · Get your bearings**

This is the real Studio dashboard running with practice data. Home is your starting point. Create builds a task. Automations holds saved tasks. Activity tracks runs. Reports holds results. Settings controls the runner.

**03:06 · Check my computer**

Choose Check my computer. This demonstration runs on Linux, so Windows controls are unavailable here. On your laptop, review any warnings. The silent and visible browser tests open temporary blank pages. Test each mode separately.

**03:22 · Choose a practice recipe**

Select Create and then Try a recipe. You can do this without a database, a work file, or a Copilot account. We'll use the built-in regional summary.

**03:32 · Keep the sample values**

Leave the file name as regional.xlsx, and the minimum at one. This minimum is a check on the number of rows. Choose Review steps.

**03:42 · Read from top to bottom**

Our recipe loads three sample rows, checks the columns, saves local progress, and writes an Excel workbook. Use Preview to see what runs, where the output goes, and whether anyone needs to be present.

**03:55 · Inspect before saving**

Check the trigger first. Manual means this only starts on request. Check the output name, the steps, and any permissions. Close Preview and choose Save task.

**04:06 · Leave it switched off**

Choose Save for testing. This keeps automatic runs off. A supervised test still performs real actions, so start with practice data and review anything that could submit, send, or change a record.

**04:19 · Run one supervised test**

In Automations, find Regional summary. Choose Test. Check the task once more, then choose Queue supervised test. Studio moves to Activity while the runner works.

**04:31 · Wait for completion**

Look for a completed run. If a task needs your attention, check Approvals and read the action before accepting it. Don't press Run again just because a browser or download is taking time.

**04:43 · Find your workbook**

Open Reports. Choose Preview beside Regional summary. This gives you a quick check before you download a copy or rely on the result.

**04:52 · Check all three rows**

There should be three data rows. Two belong to North and one to South. Check the amounts, then close the preview. If the data looks wrong, fix the task and test again.

**05:03 · Download a copy**

Choose File options, then Download a copy. The original stays in the run folder. You can also archive a verified copy, or compare two compatible reports using a unique key.

**05:16 · Check the answer**

Open the workbook. The Summary total should be 48. The By group sheet should show 36 for North and twelve for South. The Data sheet highlights both amounts below fifteen. These checks catch mistakes that a green status alone would miss.

**05:31 · Enable after review**

Go back to Automations and enable the tested task. It's still manual. After a software update, test your version two tasks again and renew approvals before depending on them.


## 05:43  Build a weekday report

**05:43 · Describe a task**

Now suppose a sales file arrives each weekday. In Create, type, Make a chart from a CSV every weekday at 09:30. Use the 24-hour clock shown here and click Suggest steps.

**05:56 · Choose Excel and CSV**

The local assistant recognizes keywords and timing. Choose Excel and CSV. Read the proposed frequency. A suggestion is a starting point, so check every field before you save.

**06:09 · Connect your own file**

Try a copy of a file with columns called region and amount. Enter its full path. Choose region for labels, amount for values, and a new workbook name. Confirm weekdays and the time, then open the builder.

**06:23 · Check the file and schedule**

In the builder, inspect the Read step, chart settings and output. For different headings, drop a file in Column mapping, rename the fields, and move the mapping step just after Read. You still need the original file path.

**06:37 · Make a schedule you can trust**

Save for testing, check a supervised result, then enable. Check Schedule for the next date. Use a watched folder for files with changing names. Keep outputs outside that folder so a report cannot trigger itself.

**06:51 · Find a tool quickly**

Press Ctrl+K and search for checkpoint. In the builder you can add an action from search. A checkpoint helps an explicit retry resume a local transformation when the input, approval and software still match.


## 07:05  Automate a practice website

**07:05 · Try a safe local website**

Let's automate a real form, with no login and no outside connection. Download the practice files linked under the video. Extract them beside the outer setup file. The practice folder contains a website, a Python example, and a sample sales file.

**07:22 · Start the practice site**

Run this command in the outer folder and leave that window open. It serves only the practice site folder on your laptop. Open the address shown here in your browser. If the port is busy, stop and check what's using it.

**07:36 · Do it yourself once**

Our practice site is a dispatch desk. Enter the fictional reference, 007. Click Find shipment. The site waits a moment before showing the result. The leading zeroes matter, so we'll treat this reference as text.

**07:50 · Know what success looks like**

For 007, the status should say Ready for pickup. Try another number and notice the different answer. A script should check the actual result. A successful click by itself tells us very little.

**08:04 · Record without code**

To try recording, choose Create, then Record. Enter the practice address and select an installed browser. Choose Open website. Use the new browser that AutoWeb opens. It has its own session, separate from your regular browser.

**08:19 · Record only the useful steps**

Complete any sign in before recording. Choose Start recording. Type the reference and click Find shipment. Return to Studio and choose Finish. Inspect the captured selectors and any saved values. Test on the practice site before replaying actions elsewhere.

**08:36 · Inspect the recorded flow**

The recording gives us a fill and a click. Open the fill action and read its variable name. Here it's field underscore one. Yours can be different if you also clicked into the text box. Use exactly the name you see.

**08:50 · Connect the recorded input**

Expand Variables and advanced settings. In Input values, enter the object shown here, using your field name. The quotes around 007 preserve the zeroes. Never put a password in this field.

**09:04 · Check the result on replay**

Select Wait and add a browser action after the click. Enter hash status as its selector. Give the task a unique name and job ID. Save for testing. In Activity, choose Start now when prompted, and review any approval. Check the result in History.

**09:21 · Read the Python example**

Here's the code route. The example adds the installed AutoWeb folder to the Python search path. Browser opens a temporary profile and limits navigation to our practice site. A context manager closes the browser even if a step fails.

**09:37 · Fill, click, then wait**

The hash sign in these selectors means an element ID. We fill the reference, click the button, and wait for the result element to appear. This handles a slow response without guessing how many seconds to sleep.

**09:51 · Verify and save**

Read the status. If it differs from our expected text, the script stops. Otherwise, write the reference and status into a new local file. Keeping a unique file name protects your previous result.

**10:04 · Run it yourself**

Open a second Command Prompt in the outer folder. Run the Python example with Edge or Chrome. Check the saved file. This demonstration used Chromium. When you're finished, press Ctrl+C in the server window.


## 10:18  Design with Copilot

**10:18 · Two ways to use Copilot**

Copilot has two different jobs here. A new draft proposes a workflow for you to inspect. A new request can run a task you've already registered. Let's design one first, using a sample reply and no live chat connection.

**10:34 · Limit what you share**

Choose New draft. Leave locations unchecked for this exercise. Add a short definition, like region means sales area. Keep the manual reply option, then choose Start request. For real files, share only approved aliases from the Library.

**10:51 · Use the session document**

Download instructions and read the document. It contains a fresh request identifier, the available actions, and an example. Share the reviewed document with an approved Copilot chat. Use the current prefix if Studio displays one.

**11:06 · Give a precise instruction**

Ask for a manual report using only sample data. Group the amounts by region and export an Excel file called totals. Ask for just the draft object. This gives Copilot a clear input, operation, output, and boundary.

**11:22 · Check a sample reply**

This is a prepared example, not a live Copilot answer. Choose Review reply. Paste only the complete JSON object, with the request identifier from your own session. Remove any surrounding explanation or code fences. Then choose Check proposal.

**11:39 · Read the proposal**

Open Review proposal. Look for three actions. Load the sample, group by region, then export. Reject unexpected actions, especially scripts or uploads. Python code runs with your account permissions, so always review the actual source.

**11:56 · Open a local draft**

Choose Open draft. Verify that it's manual. Save for testing, run the supervised test, and inspect the two grouped rows. You decide whether to enable it. The incoming design alone has no permission to run.

**12:10 · Ask for a code review**

You can also ask Copilot to review a script. Share the approved handover guide and the practice script. Ask it to explain what happens for an unknown shipment. Review any suggested changes, then test a separate copy locally. A chat reply is never proof that code is safe.


## 12:28  Run a registered task

**12:28 · Choose a reviewed task**

For the second Copilot exercise, use an enabled manual task. We'll use the grouped report we just tested. Only supported task types can be registered. A recipe with a checkpoint or chart step won't work for this example.

**12:44 · Register a public alias**

In Copilot choose Register task. Select the grouped report and enter the public alias, sample. Leave the lookup field blank and file sharing off. Registering a task makes it available for selection in a later request.

**12:59 · Allow one task, once**

Choose New request. Select Manual handoff. Allow one round and select the sample task. To follow along, allow a status summary for this manual request. Start the request. Download the new instructions. This document describes the exact tasks that this conversation may request.

**13:17 · Check before you queue**

Ask Copilot to run sample once. Compare its reply with the exact execute example in your instructions. Check the current request, round, and task. Here we use the supplied example. Verify and queue can start real work.

**13:33 · Review the return packet**

Wait for completion. Review the return packet and check the local workbook. In manual mode, you decide what to share back. If the task or source changes, review it and register it again.

**13:45 · Connect only with permission**

An optional private Teams or Edge chat needs a verified account, conversation, and controls. Use the synthetic receipt test in the guide first. Keep Teams attachments manual. If a send is uncertain, check the conversation before sending again.


## 14:02  SQL Lab and CSV lookups

**14:02 · Begin with a harmless query**

Now for SQL Lab. This is a walkthrough using a harmless example and an offline plan. We won't connect to a company database. Save the single statement shown here as query.sql, in the outer folder. Choose UTF-8 and All files.

**14:19 · Inspect without submitting**

Run the plan command. You should see one select stage. Planning checks the script structure locally. It doesn't submit a query, check your database permissions, or prove the query will succeed.

**14:32 · Set the approved site**

Run configure once and enter your approved, secure SQL Lab address. Use the correct path ending shown here. For actual runs, use the browser AutoWeb opens. Handle any sign in or managed prompts yourself.

**14:46 · Run one selected statement**

On an approved test system, run the Edge command once with a limit of ten. The runner works in the active editor. It selects the statement and checks the limit for each stage. Leave the editor alone until the run finishes.

**15:01 · Check the file and limit**

Look for a new CSV with one column called demo and the value one. On a real report, a row count equal to your limit might mean missing data. A result limit doesn't limit database writes or the amount scanned.

**15:15 · Handle a longer script**

Separate statements with semicolons. By default, only a final select produces a CSV. Use the --each option for numbered files from multiple selects. Table creation needs separate approval. Keep the stage journal and check query history before retrying any uncertain action.

**15:34 · Turn SQL into a workbook**

For Studio, choose SQL Lab in Create. Set the local query file and approved address. In the builder, confirm the database, catalog, schema and limit. Start with an assisted manual test. Review the result before adding a weekday trigger.

**15:50 · Match a CSV to SQL results**

For a list of identifiers, choose Build a SQL lookup. Point the source to an approved CSV. Match the key exactly to the header and choose a small batch. The example uses fictional numeric identifiers. Keep real records on approved storage.

**16:07 · Reconcile before sharing**

Use one reviewed select with the accounts placeholder shown here. Return the key alongside the value. Check input counts, missing matches and duplicates in the workbook. If you register this task with Copilot, give the input a public alias. Keep the file local by default.


## 16:24  Work safely in the background

**16:24 · Keep your screen free**

Choose Silent for a compatible report. Test that mode separately. A silent browser won't switch to a visible one if it fails. Assisted work waits for you. Desktop input needs an unlocked, attended session.

**16:39 · Choose what happens after sleep**

Your laptop cannot run a report while it's asleep or powered off. For a daily snapshot, choose Latest only. If each reporting date matters, choose Ask on return, or set a limited backlog and a deadline.

**16:53 · Resume after an outage**

After waking up, make sure the runner is active. Reconnect to the network or your approved VPN. Open Activity, then Recovery. Look for a waiting task or missed date. Use Check now or Recover date when offered.

**17:07 · Control interruptions**

Set quiet hours or Do not disturb while working. Balanced adjusts workload on Windows. Quiet uses one worker. Independent tasks can run in parallel, but shared browser profiles and desktop actions need exclusive access.

**17:23 · Record a desktop routine**

On Windows, use Create, Record, and List windows. Select the applications you need. Hover over a control and press Ctrl+Alt+F8 for each step. Switch windows deliberately. Finish and edit the steps before testing.

**17:38 · Know when to stop**

Use exact window titles and named controls. If the display scale, focus, or target changes, stop and inspect it. Ctrl+Alt+F10 is the Windows emergency stop. Check that the hotkey is available before testing.

**17:53 · Investigate a problem**

If a run fails, open History and inspect Details. Note the last confirmed step. If a click, database change, or message may have succeeded, check the destination first. Never retry an uncertain submission just to clear a warning.

**18:10 · When Edge will not open**

From the inner folder, run the browser doctor. Connected to local DevTools confirms a local connection, not access to your site. If the window closes or a security warning appears, stop and check with your administrator. Share only reviewed diagnostics.

**18:27 · Keep a recovery copy**

Choose a private backup folder outside the workspace. Back up task definitions and protect the original files separately. Restore opens drafts that need checking. Installer rollback restores software files. It cannot undo an email or a database change.

**18:44 · Your daily routine**

You now have a repeatable routine. Open Studio, check Activity, and review Reports. Start every new automation with a small example. Check the answer, enable only what you've tested, and keep the chapter guide nearby.
