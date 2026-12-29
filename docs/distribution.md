# Three-note distribution

Use an independently trusted copy of dist/setup.py. Each generated installer pins exactly one SHA-256 digest. Review the installer before running it. It connects only to the aiaska.me API, rejects redirects, uses normal HTTPS certificate verification and prompts for a password using getpass. Use a strong unique shared password for the three release notes. Never put credentials in arguments, code or Git.

## Install and maintain

Run these commands from the folder containing the standalone installer. The default destination is a new AutoWeb subfolder. Use --dest PATH to change it.

- python setup.py doctor checks the runtimes and browser locations.
- python setup.py install downloads and verifies all three parts before staging files. It never runs downloaded code.
- python setup.py verify checks installed release files against the receipt and installer digest. It ignores extra user files.
- python setup.py update installs the version pinned in a newly trusted installer. Use --sha256 DIGEST to explicitly select another independently verified release.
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
3. Commit the reviewed files and confirm the tree is clean. Run python tools/publish.py --publish only for an authorized release. Enter the shared note password when prompted. Keep a single default tab per note.
4. Confirm all three reads and the full release hash. Distribute the installer through a separate trusted channel.

The publisher stores one deterministic JSON file map with per-file hashes. Base64 preserves exact bytes through rich-text conversion. It is an encoding, not encryption. Each of autoweb1, autoweb2 and autoweb3 stores a third, marked with the release digest. The publisher uses the documented append endpoint, skips existing matching parts and never deletes earlier releases. Only a complete matching set can install. The installer reads the default tab (`t1` when multiple tabs exist) from each note's data endpoint. It has a 4 MiB response limit per note. Archive old releases before the notes approach that size.
