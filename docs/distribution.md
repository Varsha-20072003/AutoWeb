# Three-note distribution

Use an independently trusted copy of dist/setup.py. Each generated installer pins exactly one SHA-256 digest. Review the installer before running it. It connects only to the aiaska.me API, rejects redirects, uses normal HTTPS certificate verification and prompts for a password using getpass. Use a strong unique shared password for the three release notes. Never put credentials in arguments, code or Git.

## Updating to the 4.0 beta

Exit the runner before any update. The same 3.1 or later installer can select the beta using its independent release digest. Prior releases stay in their existing tabs. After verifying the update, launch the BAT in tools and run the offline sample before trying a real job. For Windows checks see [the pilot guide](runner.md). A rollback restores the previous managed files. It does not remove user data or clear job approvals.

## Updating to 3.1 or 3.2

If you already have the outer 3.1 installer, keep it. Version 3.2 uses the same release tabs.

Replace the **outer** `setup.py` with the reviewed 3.1 copy. Leave the inner installation alone. The old default tabs have little space left. The new installer looks up the single text tab named **AutoWeb Releases 3.1** in each of the three notes. It still reads the original Main tab for older digests. It does not fetch private tab contents.

With the source installer use `python setup.py update --sha256 DIGEST` followed by `python setup.py verify --sha256 DIGEST` from the outer folder. Use the trusted release commit digest for DIGEST. The pinned installer already contains the digest. Both verify all files before installing. The normal update never submits SQL.

## Install and maintain

Run these commands from the folder containing the standalone installer. The default destination is a new AutoWeb subfolder. Use --dest PATH to change it.

- python setup.py doctor checks the runtimes and browser locations.
- python setup.py install downloads and verifies all three parts before staging files. The default command stops after installation.
- python setup.py verify checks installed release files against the receipt and installer digest. It ignores extra user files.
- python setup.py update installs the version pinned in a newly trusted installer. Use --sha256 DIGEST to explicitly select another independently verified release.
- Add `--sql-check edge` to install or update to explicitly start the [SQL Lab check](sql-lab-check.md) after verification. This is optional. Standard install and update operations only stage files.
- python setup.py rollback restores the previous verified file set and preserves current user scripts. Verify with the corresponding older installer or its digest.

Keep workflows outside managed source files. Changes to managed files, linked paths and collisions block updates. Close running tools before updates. Prior installations are retained as sibling .previous directories and may contain private files. Protect them accordingly. The unpinned source setup.py checks the local receipt for verify when no trusted digest is supplied. A receipt alone cannot prove provenance.

## Updating from 3.0.2

If the 3.0.2 installer printed a warning about `PurePath.is_reserved()` followed by `Installed in`, installation succeeded. Version 3.0.3 replaces this deprecated check and works without that method on Python 3.15.

Close AutoWeb and replace the **outer** `setup.py` with the new pinned installer. Open a terminal in the folder containing that file and the installed `AutoWeb` subfolder. If both folders are named AutoWeb, start in the outer one. Leave the files inside the installed folder unchanged.

```powershell
python setup.py update
python setup.py verify
cd AutoWeb
python -m autoweb doctor edge
```

The pinned installer prompts only for the notepad password. With the source copy from GitHub, first paste the 64-character release SHA-256 from the trusted release commit. Wait for the hidden password prompt before entering the notepad password. No characters appear as you type it. Check for the expected version in the verification output. Use `chrome` in the final command for Google Chrome.

## Maintainers

Review the Git file list, stages and working contents before publishing. Offline builds use the current UTF-8 contents of tracked paths. Publishing requires a clean commit and reads file contents from that commit. The publisher checks the three dedicated notes before appending anything. Never stage credentials, browser profiles, work data or private notes.

1. Run both test suites and inspect git status.
2. Run python tools/publish.py to create the pinned installer and three offline text parts under dist.
3. Commit the reviewed files and confirm the tree is clean. Run python tools/publish.py --publish only for an authorized release. Enter the shared note password when prompted. Each note must already have one text tab named AutoWeb Releases 3.1. Other tabs remain untouched.
4. Confirm all three reads and the full release hash. Distribute the installer through a separate trusted channel.

The release digest covers the deterministic JSON file map and per-file hashes. Starting with 3.0.8 the publisher compresses this map with zlib before Base64 encoding (AW2). Replace older outer installers first. The current installer also reads older uncompressed AW1 releases. Mixing formats, trailing compressed data and expansion beyond 4 MiB are rejected. Each note holds a third of the encoded bytes. Publishing appends only to the named release tabs and retains prior versions. The installer limits each response to 4 MiB. Review remaining space before publishing.
