# A7b: R4-42 synthetic receipt checker (A7 plus the repeated-argument fix)

A7b is a copy of /workspace/ash-p4-alex-a7/ with one fix. Riley's Q7 case c10 gave
`--job other-fixture --job fixture-001`, and argparse kept the last value, so the
checker exited 0 with synthetic_consistent. A7b rejects any CLI flag that is given
more than once (see "Repeated CLI arguments" below). A7 itself is untouched.

Only new files were added. The seed files (README.md, SHA256.json, cases.json,
fixture.bin, verify_seed.py, seed-backup.zip) were copied unchanged from
/workspace/ash-p4-r4-42-seed/.

## Interface

- Checker path: `/workspace/ash-p4-alex-a7b/r4_42_checker.py` (A7: `/workspace/ash-p4-alex-a7/r4_42_checker.py`, unchanged)
- Python API:
  `check_receipt(receipt_json_bytes_or_obj, *, requested_job, requested_kind, requested_content_marker, fixture_bytes)`
  -> `{"outcome": <outcome>, "reason": <reason code>}`
- CLI mode A, batch cases:
  `python3 -B r4_42_checker.py --cases cases.json --fixture fixture.bin`
  It prints one line per case, `name=.. expected=.. got=match|MISMATCH outcome=.. reason=..`,
  then a summary line.
- CLI mode B, single receipt:
  `python3 -B r4_42_checker.py --receipt receipt.json --fixture fixture.bin --job J --kind K --marker M`
  It prints one line: `outcome=.. reason=..`.
- Exactly one of --cases or --receipt is required. Mode B needs all of --job, --kind
  and --marker. Giving --job/--kind/--marker with --cases is an argument error.

## Outcome vocabulary (complete)

| outcome | meaning |
| --- | --- |
| synthetic_consistent | synthetic receipt matches the request and the supplied fixture bytes. This is the best possible outcome. |
| reject | semantic failure: plan-only evidence, unsupported kind, job/kind/marker mismatch, no reopen, or hash mismatch |
| unverified | self-asserted native evidence |
| invalid | structurally bad receipt or input |

A self-asserted native claim (`evidence_kind: "native"`) returns `unverified`
(reason `native_claim_unverified`) and never passes. The checker never outputs
native acceptance. The result only ever holds `outcome` and `reason`, and never
echoes receipt contents.

## Reason codes (complete)

| reason | outcome | step |
| --- | --- | --- |
| malformed_json | invalid | 1 |
| duplicate_key | invalid | 1 |
| non_finite_number (NaN/Infinity) | invalid | 1 |
| not_object | invalid | 1 |
| non_string_key | invalid | 1 |
| unknown_field | invalid | 1 |
| missing_field | invalid | 1 |
| wrong_type | invalid | 1 |
| bad_sha256_format | invalid | 1 |
| fixture_bytes_not_bytes | invalid | 1 |
| evidence_plan_only | reject | 2 |
| native_claim_unverified | unverified | 2 |
| unknown_evidence_kind | invalid | 2 |
| job_mismatch | reject | 3 |
| unsupported_kind | reject | 4 |
| kind_mismatch | reject | 4 |
| content_marker_mismatch | reject | 5 |
| not_reopened | reject | 6 |
| repeated_argument (CLI only) | invalid | before parsing: a CLI flag given more than once |
| before_hash_mismatch | reject | 7 |
| after_hash_mismatch | reject | 8 |
| all_checks_passed | synthetic_consistent | pass |

## Order of checks (fixed, first failure wins)

1. Structure -> invalid. Covers the structural reasons above. The required fields are
   exactly job_id, kind, content_marker, evidence_kind, reopened, before_sha256 and
   after_sha256. The six text fields must be `str`. `reopened` must be a real `bool`.
   Both SHA values must be exactly 64 lowercase hex characters.
2. evidence_kind: `"plan"` -> reject; `"native"` -> unverified; `"synthetic"` continues;
   any other string -> invalid.
3. job_id vs requested_job.
4. kind: must be in {"word"}, then kind vs requested_kind.
5. content_marker vs requested_content_marker.
6. reopened must be exactly True.
7. before_sha256 vs sha256(fixture_bytes).
8. after_sha256 vs sha256(fixture_bytes).
9. Otherwise synthetic_consistent.

## Exit codes (complete)

| code | mode A (--cases) | mode B (--receipt) |
| --- | --- | --- |
| 0 | every case matches its expectation | outcome synthetic_consistent |
| 1 | at least one case mismatches | outcome reject or unverified |
| 2 | cases or fixture file unreadable or invalid (bad JSON, duplicate keys, wrong shape), or bad arguments | outcome invalid, receipt or fixture unreadable, or bad arguments |

`--help` exits 0.

## Repeated CLI arguments (A7b)

- If any of `--cases`, `--receipt`, `--fixture`, `--job`, `--kind` or `--marker` is
  given more than once, the CLI prints `outcome=invalid reason=repeated_argument`
  and exits 2. This applies in both modes, whatever order the values come in, and
  even when the repeated value is the same.
- The check runs on the raw argument list before argparse and before any file is
  opened. It counts both the `--flag value` and `--flag=value` forms, and never
  counts a flag's value as a flag.
- Prefix abbreviations are turned off (`allow_abbrev=False`). `--jo`, `--rec`,
  `--fi`, `--ki`, `--ma` and `--ca` are unrecognized arguments: argparse prints its
  usage error to stderr and the CLI exits 2. That output is not the
  `outcome=invalid` line, but it is still a fail-closed exit 2.
- The Python API `check_receipt(...)` is unchanged. Repeated arguments are a CLI-only concern.

Mode A comparison rule: an expected value of `"reject"` is satisfied by the outcome
`reject` **or** `unverified`. Any other expected value must equal the outcome exactly.

## Fail-closed choices (where the seed is silent)

- Unknown extra keys, including any path field (`path`, `file`, ...), are `invalid`
  (unknown_field). The checker never opens or follows a path or filename from a
  receipt. It hashes only the fixture_bytes the caller supplies. A test patches
  `open` and confirms the check never calls it.
- kind must be in {"word"}, the only kind the seed defines. Any other kind is
  `reject` (unsupported_kind), even when it equals the requested kind.
- SHA values must be exactly 64 lowercase hex characters. Case is never normalized,
  so uppercase or mixed case is `invalid` (bad_sha256_format).
- job_id and content_marker are compared exactly: case-sensitive, no trimming, no
  Unicode normalization (NFC/NFKC). Look-alikes such as fullwidth digits or dashes,
  and leading, trailing or newline whitespace, are mismatches.
- A receipt passed as an already-parsed dict can't carry duplicate keys, because
  dicts merge them. Duplicate-key rejection applies to JSON bytes or str input.
- SHA format is checked in step 1, so a malformed hash is `invalid` even when
  evidence_kind is native or plan.
- evidence_kind is checked before the identity checks. A native claim with a wrong
  job is still `unverified`.
- The seed's changed_artifact case has a correct before hash and a zeroed after
  hash, so its reason is after_hash_mismatch.

## Scope

The checker compares receipt fields and hashes only. It does not parse document
content, so it doesn't duplicate the R4-37/38/39 checks. Stdlib only: no network,
no Office, no ASH source.

Native acceptance still requires a cleared, owner-approved Windows session. These
synthetic results are not acceptance evidence.
