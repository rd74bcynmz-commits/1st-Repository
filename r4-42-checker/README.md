# R4-42 synthetic QA assignment

This folder contains only synthetic fixtures and this task contract. No ASH source, configuration, credentials, account data, production access, Office binaries, or real Office documents. Do not add any of those. Do not start hosted work or change billing. Do not run or control Office. Use Python standard library only.

Alex: implement a standalone read-only checker in a new file, leaving the seed unchanged. Demonstrate the six cases in cases.json. Compare the expected job ID independently of the receipt, expected document kind and content marker, positive reopen evidence, and both recorded SHA-256 values against the actual fixture bytes supplied by the caller. The consistent mock must return synthetic_consistent, not native acceptance. Treat self-asserted native status as unverified. Do not follow receipt-supplied file paths or accept duplicate fields. Return concise outcomes rather than full receipt contents.

Riley: independently verify the exact checker hash and exercise separate synthetic cases, including missing receipt fields and mismatch of the content marker or document kind. Return command, source hash, test exit status, and results. Do not self-certify an authored checker.

Offline seed verification in PowerShell with the installed Python: & (Join-Path $HOME 'AppData\Local\Programs\Python\Python314\python.exe') -I -S -B .\verify_seed.py

A verified pristine backup ZIP is beside this folder. To restore, extract to a new empty directory beside the original without overwriting working files. The production ASH build is not part of this task. Native acceptance still requires a cleared, owner-approved Windows session.