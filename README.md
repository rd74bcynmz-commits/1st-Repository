# SYNTHETIC Project ASH test components

This repository is the version-controlled home for synthetic Project ASH test components. Each component is an isolated tool plus synthetic fixtures for one requirement row. This tree is not the ASH product, and it does not hold production source or real documents.

CI runs and fixture checks are synthetic only. They are never native acceptance. Acceptance happens only on Jake's Windows machine, through the release owner (Dave).

## Hard rules

- Only synthetic fixtures and isolated tools go in. Never private ASH source, credentials, personal paths, license data or real user documents.
- CI or fixture passes are never "native acceptance". Acceptance happens only on Jake's Windows machine, through the release owner (Dave).
- No new paid services and no secrets in the repo.

## Layout

One folder per component, named by requirement row.

| Folder | Requirement row | What it holds |
| --- | --- | --- |
| `r4-42-checker/` | R4-42 | Synthetic receipt checker, seed fixtures, and unit tests |

### r4-42-checker

Included files match `r4-42-checker/SHA256SUMS.txt`. The four seed files (`README.md`, `SHA256.json`, `cases.json`, `fixture.bin`, `verify_seed.py`) also match `SHA256.json`.

`SHA256SUMS.txt` also lists `check_output.txt` and `seed-backup.zip`. Those two files are deliberately omitted. Verify only the files that are included. The component `README.md` is a hashed seed file, so this omission is recorded here rather than by editing that file.

`r4-42-checker/.gitattributes` sets `* -text` for the folder and marks `fixture.bin` binary, so a Windows checkout keeps the same bytes the hashes were computed from.

A passing `verify_seed.py`, checker run, unit test, or CI job is not acceptance evidence. Native acceptance still requires a cleared, owner-approved Windows session on Jake's machine, through Dave.
