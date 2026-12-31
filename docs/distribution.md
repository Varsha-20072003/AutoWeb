# Three-note distribution

## Get the current release

Use [Start here on Windows](start-here.md) for the current SHA-256, copyable commands and expected file count. Check the digest against the linked GitHub **release commit**. The notepad password unlocks the notes. It cannot authenticate the installer or replace the digest. Use a strong unique password and keep credentials out of commands, scripts and Git.

Start in the outer folder that contains the standalone `setup.py`. The installer uses Python's standard library, validates HTTPS certificates, rejects redirects and asks for the hidden password using getpass. The normal install and update commands download and verify files without running SQL. A version 3.1 or newer outer installer can select the current release with `--sha256`. Replace older outer installers first.

## What to keep in the notes

| Location | Purpose |
| --- | --- |
| Notepad 1 → Main | Current SHA-256, release link, update, install, verification and launch |
| Notepad 1 → SQL Lab Setup | Worked examples and troubleshooting |
| Notepad 1 → SQL Lab Check | Diagnostic reports the user explicitly chose to share |
| Notepads 2 and 3 → Main | Short directions and the current digest |
| All three → AutoWeb Releases 3.1 | Exactly one encoded portion of the current package per note |

**Keep the three release tabs.** The title `AutoWeb Releases 3.1` is a compatibility identifier. Removing any one of those tabs breaks downloads. Each tab must be unique and of type text. The installer reads the release data by tab ID and still understands the old Main format, but historical packages have been removed from the notes. Use Git history for old source versions.

## Updating or rolling back

Finish running work and exit the runner before updating or rolling back. Leave the inner installation intact. A previous local install in `AutoWeb.previous` is the source for rollback. Removing old releases from the notes does not affect that local backup.

If you need to restore the previous version, run `python setup.py rollback` from the outer folder, then verify using the trusted digest of the **restored** version. Inspect the version shown before reopening Studio. A rollback restores the managed files. It cannot reverse actions already taken by jobs.

## Install and maintain

Run these commands from the folder containing the standalone installer. The default destination is a new AutoWeb subfolder. Use --dest PATH to change it.

- python setup.py doctor checks the runtimes and browser locations.
- python setup.py install downloads and verifies all three parts before staging files. The default command stops after installation.
- python setup.py verify checks installed release files against the receipt and installer digest. It ignores extra user files.
- python setup.py update installs the version pinned in a newly trusted installer. Use --sha256 DIGEST to explicitly select another independently verified release.
- Add `--sql-check edge` to install or update to explicitly start the [SQL Lab check](sql-lab-check.md) after verification. This is optional. Standard install and update operations only stage files.
- python setup.py rollback restores the previous verified file set and preserves current user scripts. Verify with the corresponding older installer or its digest.

Keep workflows outside managed source files. Changes to managed files, linked paths and collisions block updates. Close running tools before updates. Prior installations are retained as sibling .previous directories and may contain private files. Protect them accordingly. The unpinned source setup.py checks the local receipt for verify when no trusted digest is supplied. A receipt alone cannot prove provenance.

## Maintainers

Review the Git file list, stages and working contents before publishing. Offline builds use the current UTF-8 contents of tracked paths. Publishing requires a clean commit and reads file contents from that commit. The publisher checks the three dedicated notes before appending anything. Never stage credentials, browser profiles, work data or private notes.

1. Run both test suites and inspect git status.
2. Run python tools/publish.py to create the pinned installer and three offline text parts under dist.
3. Commit the reviewed files and confirm the tree is clean. Run `python tools/publish.py --publish` only for an authorized release. The publisher appends to the named release tabs so an interrupted upload leaves the last working set available. It does not prune older packages.
4. Verify a fresh three-note download with the trusted release digest. Compare every file to the release commit and test a temporary install and update. Recover any missing part from that exact commit before removing anything.
5. Finish each authorized publication by keeping **only the verified current part** in each dedicated release tab. Before replacing text, re-read the unique tab by ID, check its revision, confirm the new part is already present and stop on unrecognized content. Never erase an entire note, user-created tabs, tables or diagnostic data. Verify the full package again after cleanup.
6. Replace old instructions in the designated guide tabs instead of appending a release log. Update the README and [Windows guide](start-here.md) with the same digest, file count and release commit link in a follow-up documentation commit. Read back the visible guide and test the copied commands. Never rebuild a published package from a later documentation commit.

The release digest covers the deterministic JSON file map and per-file hashes. The publisher compresses the map with zlib before Base64 encoding (AW2). The current installer also understands older uncompressed AW1 data. Mixing formats, trailing compressed data and expansion beyond 4 MiB are rejected. Each note holds a third of the encoded bytes. Check available space before publishing.
