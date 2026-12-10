"""R4-42 synthetic receipt checker (standalone, read-only, stdlib only).

Compares receipt fields and hashes only. It does not parse document content
(R4-37/38/39 content checks live elsewhere), never opens files named by a
receipt, and never reports native acceptance. Best outcome: synthetic_consistent.

Fixed evaluation order (first failure wins):
  1. structure  -> invalid : JSON syntax, duplicate keys, NaN/Infinity, not an
                   object, missing/unknown fields, wrong types, SHA not
                   64 lowercase hex, fixture_bytes not bytes
  2. evidence_kind -> "plan": reject(evidence_plan_only);
                   "native": unverified(native_claim_unverified);
                   other string: invalid(unknown_evidence_kind)
  3. job_id        -> reject(job_mismatch)
  4. kind          -> reject(unsupported_kind) if kind not in ALLOWED_KINDS {"word"};
                   -> reject(kind_mismatch) if kind != requested_kind
  5. content_marker-> reject(content_marker_mismatch)
  6. reopened      -> reject(not_reopened)   (must be exactly True)
  7. before_sha256 -> reject(before_hash_mismatch)
  8. after_sha256  -> reject(after_hash_mismatch)
  pass             -> synthetic_consistent(all_checks_passed)

CLI cases comparison: expected "reject" is satisfied by outcome "reject" OR
"unverified"; any other expected value must equal the outcome exactly.
"""
import argparse
import hashlib
import json
import re
import sys

FIELDS = ("job_id", "kind", "content_marker", "evidence_kind", "reopened",
          "before_sha256", "after_sha256")
STRING_FIELDS = ("job_id", "kind", "content_marker", "evidence_kind",
                 "before_sha256", "after_sha256")
ALLOWED_KINDS = frozenset({"word"})  # the only kind the seed defines
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")


class _DupKey(ValueError):
    pass


class _NonFinite(ValueError):
    pass


def _pairs(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise _DupKey()
        obj[k] = v
    return obj


def _constant(_name):
    raise _NonFinite()


def strict_loads(data):
    """Parse JSON bytes/str; raise _DupKey / _NonFinite / ValueError / UnicodeDecodeError."""
    if isinstance(data, (bytes, bytearray)):
        data = bytes(data).decode("utf-8")
    return json.loads(data, object_pairs_hook=_pairs, parse_constant=_constant)


def _r(outcome, reason):
    return {"outcome": outcome, "reason": reason}


def _invalid(reason):
    return _r("invalid", reason)


def check_receipt(receipt_json_bytes_or_obj, *, requested_job, requested_kind,
                  requested_content_marker, fixture_bytes):
    r = receipt_json_bytes_or_obj
    # 1. structure
    if isinstance(r, (bytes, bytearray, str)):
        try:
            r = strict_loads(r)
        except _DupKey:
            return _invalid("duplicate_key")
        except _NonFinite:
            return _invalid("non_finite_number")
        except (ValueError, UnicodeDecodeError, RecursionError):
            return _invalid("malformed_json")
    if type(r) is not dict:
        return _invalid("not_object")
    if any(not isinstance(k, str) for k in r):
        return _invalid("non_string_key")
    keys = set(r)
    if keys - set(FIELDS):
        return _invalid("unknown_field")
    if set(FIELDS) - keys:
        return _invalid("missing_field")
    for f in STRING_FIELDS:
        if type(r[f]) is not str:
            return _invalid("wrong_type")
    if type(r["reopened"]) is not bool:
        return _invalid("wrong_type")
    if not (_HEX64.match(r["before_sha256"]) and _HEX64.match(r["after_sha256"])):
        return _invalid("bad_sha256_format")
    if not isinstance(fixture_bytes, (bytes, bytearray)):
        return _invalid("fixture_bytes_not_bytes")

    # 2. evidence kind
    ek = r["evidence_kind"]
    if ek == "plan":
        return _r("reject", "evidence_plan_only")
    if ek == "native":
        return _r("unverified", "native_claim_unverified")
    if ek != "synthetic":
        return _invalid("unknown_evidence_kind")

    # 3-6. identity and reopen evidence
    if r["job_id"] != requested_job:
        return _r("reject", "job_mismatch")
    if r["kind"] not in ALLOWED_KINDS:
        return _r("reject", "unsupported_kind")
    if r["kind"] != requested_kind:
        return _r("reject", "kind_mismatch")
    if r["content_marker"] != requested_content_marker:
        return _r("reject", "content_marker_mismatch")
    if r["reopened"] is not True:
        return _r("reject", "not_reopened")

    # 7-8. hashes of the caller-supplied fixture bytes only
    actual = hashlib.sha256(bytes(fixture_bytes)).hexdigest()
    if r["before_sha256"] != actual:
        return _r("reject", "before_hash_mismatch")
    if r["after_sha256"] != actual:
        return _r("reject", "after_hash_mismatch")
    return _r("synthetic_consistent", "all_checks_passed")


def expectation_met(expected, outcome):
    if expected == "reject":
        return outcome in ("reject", "unverified")
    return expected == outcome


class _InputError(Exception):
    pass


def _read(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        raise _InputError("unreadable_input")


_CASE_FIELDS = {"name", "expected", "receipt", "requested_job", "requested_kind",
                "requested_content_marker"}


def run_cases(cases_path, fixture_path):
    """Return (lines, exit_code)."""
    cases_raw = _read(cases_path)
    fixture = _read(fixture_path)
    try:
        cases = strict_loads(cases_raw)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise _InputError("invalid_cases_json")
    if type(cases) is not list:
        raise _InputError("cases_not_list")
    lines, ok = [], True
    for c in cases:
        if type(c) is not dict or set(c) != _CASE_FIELDS:
            raise _InputError("invalid_case_shape")
        if not all(type(c[k]) is str for k in _CASE_FIELDS - {"receipt"}):
            raise _InputError("invalid_case_shape")
        res = check_receipt(c["receipt"], requested_job=c["requested_job"],
                            requested_kind=c["requested_kind"],
                            requested_content_marker=c["requested_content_marker"],
                            fixture_bytes=fixture)
        met = expectation_met(c["expected"], res["outcome"])
        ok = ok and met
        lines.append("name=%s expected=%s got=%s outcome=%s reason=%s" % (
            c["name"], c["expected"], "match" if met else "MISMATCH",
            res["outcome"], res["reason"]))
    lines.append("summary: %d cases, %s" % (len(cases), "all match" if ok else "MISMATCH"))
    return lines, (0 if ok else 1)


def run_single(receipt_path, fixture_path, job, kind, marker):
    receipt = _read(receipt_path)
    fixture = _read(fixture_path)
    res = check_receipt(receipt, requested_job=job, requested_kind=kind,
                        requested_content_marker=marker, fixture_bytes=fixture)
    line = "outcome=%s reason=%s" % (res["outcome"], res["reason"])
    code = {"synthetic_consistent": 0, "reject": 1, "unverified": 1}.get(res["outcome"], 2)
    return line, code


CLI_FLAGS = ("--cases", "--receipt", "--fixture", "--job", "--kind", "--marker")


def repeated_flag(argv):
    """True if any CLI flag appears more than once (same-value repeats count)."""
    counts = {}
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "--":
            break  # everything after is positional
        if tok.startswith("--"):
            name = tok.split("=", 1)[0]
            if name in CLI_FLAGS:
                counts[name] = counts.get(name, 0) + 1
                if counts[name] > 1:
                    return True
                if "=" not in tok:
                    i += 1  # skip this flag's value so it is not read as a flag
        i += 1
    return False


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if repeated_flag(argv):
        print("outcome=invalid reason=repeated_argument")
        return 2
    ap = argparse.ArgumentParser(description="R4-42 synthetic receipt checker",
                                 allow_abbrev=False)
    ap.add_argument("--cases")
    ap.add_argument("--receipt")
    ap.add_argument("--fixture", required=True)
    ap.add_argument("--job")
    ap.add_argument("--kind")
    ap.add_argument("--marker")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    single = (a.receipt, a.job, a.kind, a.marker)
    if (a.cases is None) == (a.receipt is None):
        print("error: use exactly one of --cases or --receipt")
        return 2
    if a.cases is not None and any(v is not None for v in single[1:]):
        print("error: --job/--kind/--marker only apply to --receipt")
        return 2
    if a.receipt is not None and any(v is None for v in single):
        print("error: --receipt requires --job, --kind and --marker")
        return 2
    try:
        if a.cases is not None:
            lines, code = run_cases(a.cases, a.fixture)
        else:
            line, code = run_single(a.receipt, a.fixture, a.job, a.kind, a.marker)
            lines = [line]
    except _InputError as e:
        print("error: %s" % e)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
