"""Tests for r4_42_checker (synthetic data only)."""
import hashlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import r4_42_checker as ck

HERE = os.path.dirname(os.path.abspath(__file__))
def read(name):
    with open(os.path.join(HERE, name), "rb") as fh:
        return fh.read()


FIXTURE = read("fixture.bin")
CASES = json.loads(read("cases.json"))
H = hashlib.sha256(FIXTURE).hexdigest()
REQ = dict(requested_job="fixture-001", requested_kind="word",
           requested_content_marker="PAPER-113")


def base():
    return {"job_id": "fixture-001", "kind": "word", "content_marker": "PAPER-113",
            "evidence_kind": "synthetic", "reopened": True,
            "before_sha256": H, "after_sha256": H}


def run(receipt, fixture=FIXTURE, **req):
    kw = dict(REQ)
    kw.update(req)
    return ck.check_receipt(receipt, fixture_bytes=fixture, **kw)


class SeedCases(unittest.TestCase):
    def test_six_seed_cases(self):
        self.assertEqual(len(CASES), 6)
        for c in CASES:
            with self.subTest(c["name"]):
                res = ck.check_receipt(c["receipt"], requested_job=c["requested_job"],
                                       requested_kind=c["requested_kind"],
                                       requested_content_marker=c["requested_content_marker"],
                                       fixture_bytes=FIXTURE)
                self.assertTrue(ck.expectation_met(c["expected"], res["outcome"]), res)

    def test_seed_reasons(self):
        want = {"consistent_synthetic": ("synthetic_consistent", "all_checks_passed"),
                "wrong_job": ("reject", "job_mismatch"),
                "changed_artifact": ("reject", "after_hash_mismatch"),
                "no_reopen": ("reject", "not_reopened"),
                "plan_only": ("reject", "evidence_plan_only"),
                "fake_native_claim": ("unverified", "native_claim_unverified")}
        for c in CASES:
            res = ck.check_receipt(c["receipt"], requested_job=c["requested_job"],
                                   requested_kind=c["requested_kind"],
                                   requested_content_marker=c["requested_content_marker"],
                                   fixture_bytes=FIXTURE)
            self.assertEqual((res["outcome"], res["reason"]), want[c["name"]])


class Structure(unittest.TestCase):
    def test_bytes_input_ok(self):
        self.assertEqual(run(json.dumps(base()).encode())["outcome"], "synthetic_consistent")

    def test_duplicate_key(self):
        s = json.dumps(base())[:-1] + ', "job_id": "fixture-001"}'
        self.assertEqual(run(s.encode()), {"outcome": "invalid", "reason": "duplicate_key"})

    def test_nan_and_infinity(self):
        for tok in ("NaN", "Infinity", "-Infinity"):
            s = json.dumps(base()).replace('"reopened": true', '"reopened": ' + tok)
            self.assertEqual(run(s), {"outcome": "invalid", "reason": "non_finite_number"})

    def test_malformed_json(self):
        self.assertEqual(run(b"{not json")["reason"], "malformed_json")
        self.assertEqual(run(b"\xff\xfe")["reason"], "malformed_json")

    def test_not_object(self):
        for v in ([], "[]", 5, None):
            self.assertEqual(run(v)["reason"], "not_object")

    def test_missing_field(self):
        for f in ck.FIELDS:
            r = base(); del r[f]
            self.assertEqual(run(r), {"outcome": "invalid", "reason": "missing_field"})

    def test_unknown_field(self):
        r = base(); r["extra"] = "x"
        self.assertEqual(run(r), {"outcome": "invalid", "reason": "unknown_field"})

    def test_bool_typed_hash(self):
        r = base(); r["before_sha256"] = True
        self.assertEqual(run(r), {"outcome": "invalid", "reason": "wrong_type"})

    def test_uppercase_or_bad_hex(self):
        for bad in (H.upper(), H[:-1], H + "0", "g" * 64):
            r = base(); r["after_sha256"] = bad
            self.assertEqual(run(r), {"outcome": "invalid", "reason": "bad_sha256_format"})

    def test_reopened_as_1_or_string(self):
        for v in (1, 0, "true", "True", None):
            r = base(); r["reopened"] = v
            self.assertEqual(run(r), {"outcome": "invalid", "reason": "wrong_type"})

    def test_path_field_never_opened(self):
        r = base(); r["path"] = "/nonexistent/receipt-supplied.bin"
        with mock.patch("builtins.open", side_effect=AssertionError("opened")) as op:
            res = run(r)
            self.assertEqual(res, {"outcome": "invalid", "reason": "unknown_field"})
            op.assert_not_called()

    def test_fixture_not_bytes(self):
        self.assertEqual(run(base(), fixture="text")["reason"], "fixture_bytes_not_bytes")


class Semantics(unittest.TestCase):
    def test_wrong_kind(self):
        r = base(); r["kind"] = "excel"  # QA: kinds outside {"word"} -> unsupported_kind
        self.assertEqual(run(r), {"outcome": "reject", "reason": "unsupported_kind"})
        self.assertEqual(run(base(), requested_kind="excel"),
                         {"outcome": "reject", "reason": "kind_mismatch"})

    def test_wrong_marker(self):
        r = base(); r["content_marker"] = "PAPER-999"
        self.assertEqual(run(r), {"outcome": "reject", "reason": "content_marker_mismatch"})

    def test_fixture_bytes_differ(self):
        self.assertEqual(run(base(), fixture=FIXTURE + b"x"),
                         {"outcome": "reject", "reason": "before_hash_mismatch"})

    def test_unknown_evidence_kind(self):
        r = base(); r["evidence_kind"] = "SYNTHETIC"
        self.assertEqual(run(r), {"outcome": "invalid", "reason": "unknown_evidence_kind"})

    def test_evidence_precedence_over_mismatch(self):
        r = base(); r["evidence_kind"] = "native"; r["job_id"] = "other"
        self.assertEqual(run(r)["outcome"], "unverified")
        r["evidence_kind"] = "synthetic"; r["before_sha256"] = "ZZ"
        self.assertEqual(run(r)["reason"], "bad_sha256_format")

    def test_no_native_acceptance_and_no_echo(self):
        for ek in ("synthetic", "native", "plan", "x"):
            r = base(); r["evidence_kind"] = ek
            res = run(r)
            self.assertIn(res["outcome"], ("synthetic_consistent", "reject", "unverified", "invalid"))
            blob = json.dumps(res)
            for secret in ("fixture-001", "PAPER-113", H):
                self.assertNotIn(secret, blob)


class CLI(unittest.TestCase):
    def cli(self, cases_bytes, fixture_bytes=FIXTURE):
        with tempfile.TemporaryDirectory() as d:
            cp, fp = os.path.join(d, "c.json"), os.path.join(d, "f.bin")
            if cases_bytes is not None:
                with open(cp, "wb") as fh:
                    fh.write(cases_bytes)
            with open(fp, "wb") as fh:
                fh.write(fixture_bytes)
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf):
                code = ck.main(["--cases", cp, "--fixture", fp])
            return code, buf.getvalue()

    def test_seed_cli(self):
        code, out = self.cli(read("cases.json"))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("got=match"), 6)

    def test_mismatch_exit_1(self):
        cases = json.loads(json.dumps(CASES)); cases[1]["expected"] = "synthetic_consistent"
        code, _ = self.cli(json.dumps(cases).encode())
        self.assertEqual(code, 1)

    def test_input_errors_exit_2(self):
        self.assertEqual(self.cli(None)[0], 2)
        self.assertEqual(self.cli(b"[{")[0], 2)
        self.assertEqual(self.cli(b'[{"name":"a","name":"b"}]')[0], 2)
        self.assertEqual(self.cli(b"{}")[0], 2)


class QAFailClosed(unittest.TestCase):
    def test_unknown_keys_incl_path_never_opened(self):
        for key in ("path", "file", "filename", "artifact_path"):
            r = base(); r[key] = "/nonexistent/x.bin"
            with mock.patch("builtins.open", side_effect=AssertionError("opened")) as op:
                self.assertEqual(run(r), {"outcome": "invalid", "reason": "unknown_field"})
                op.assert_not_called()

    def test_kind_outside_allowed_set_rejected(self):
        for k in ("excel", "powerpoint", "Word", "WORD", "word "):
            r = base(); r["kind"] = k
            self.assertEqual(run(r, requested_kind=k),
                             {"outcome": "reject", "reason": "unsupported_kind"})
        r = base(); r["kind"] = "excel"
        self.assertEqual(run(r)["reason"], "unsupported_kind")
        self.assertEqual(run(base(), requested_kind="excel"),
                         {"outcome": "reject", "reason": "kind_mismatch"})

    def test_hex_case_not_normalized(self):
        for f in ("before_sha256", "after_sha256"):
            r = base(); r[f] = H.upper()
            self.assertEqual(run(r), {"outcome": "invalid", "reason": "bad_sha256_format"})
            mixed = H[:10].upper() + H[10:]
            r = base(); r[f] = mixed
            if mixed != H:
                self.assertEqual(run(r)["reason"], "bad_sha256_format")

    def test_exact_identity_no_trim_case_or_unicode(self):
        variants_job = ["Fixture-001", "fixture-001 ", " fixture-001",
                        "fixture\u2011001", "\uff46ixture-001"]
        for v in variants_job:
            r = base(); r["job_id"] = v
            self.assertEqual(run(r), {"outcome": "reject", "reason": "job_mismatch"}, v)
        variants_marker = ["paper-113", "PAPER-113 ", "PAPER\u2011113",
                           "PAPER-1\uff11\uff13", "PAPER-113\n"]
        for v in variants_marker:
            r = base(); r["content_marker"] = v
            self.assertEqual(run(r), {"outcome": "reject", "reason": "content_marker_mismatch"}, v)
        # composed vs decomposed Unicode compared as-is
        r = base(); r["content_marker"] = "PAPER-\u00c9"
        self.assertEqual(run(r, requested_content_marker="PAPER-E\u0301")["reason"],
                         "content_marker_mismatch")


class SingleReceiptCLI(unittest.TestCase):
    def single(self, receipt_bytes, extra=()):
        with tempfile.TemporaryDirectory() as d:
            rp, fp = os.path.join(d, "r.json"), os.path.join(d, "f.bin")
            if receipt_bytes is not None:
                with open(rp, "wb") as fh:
                    fh.write(receipt_bytes)
            with open(fp, "wb") as fh:
                fh.write(FIXTURE)
            buf = io.StringIO()
            args = ["--receipt", rp, "--fixture", fp, "--job", "fixture-001",
                    "--kind", "word", "--marker", "PAPER-113"]
            with mock.patch("sys.stdout", buf):
                code = ck.main(args + list(extra))
            return code, buf.getvalue().strip()

    def by_name(self, name):
        return json.dumps(next(c["receipt"] for c in CASES if c["name"] == name)).encode()

    def test_seed_receipts(self):
        want = {"consistent_synthetic": (0, "outcome=synthetic_consistent reason=all_checks_passed"),
                "wrong_job": (1, "outcome=reject reason=job_mismatch"),
                "plan_only": (1, "outcome=reject reason=evidence_plan_only"),
                "fake_native_claim": (1, "outcome=unverified reason=native_claim_unverified")}
        for n, w in want.items():
            self.assertEqual(self.single(self.by_name(n)), w)

    def test_invalid_or_unreadable_exit_2(self):
        self.assertEqual(self.single(None)[0], 2)
        s = json.dumps(base())[:-1] + ', "job_id": "fixture-001"}'
        self.assertEqual(self.single(s.encode()), (2, "outcome=invalid reason=duplicate_key"))
        r = base(); r["path"] = "x"
        self.assertEqual(self.single(json.dumps(r).encode()), (2, "outcome=invalid reason=unknown_field"))

    def test_mode_argument_errors(self):
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            self.assertEqual(ck.main(["--fixture", "f"]), 2)
            self.assertEqual(ck.main(["--cases", "c", "--receipt", "r", "--fixture", "f"]), 2)
            self.assertEqual(ck.main(["--receipt", "r", "--fixture", "f"]), 2)
            self.assertEqual(ck.main(["--cases", "c", "--fixture", "f", "--job", "j"]), 2)



class RepeatedArgument(unittest.TestCase):
    """A7b: a CLI flag given more than once is invalid (repeated_argument), exit 2."""
    FLAGS = ("--cases", "--receipt", "--fixture", "--job", "--kind", "--marker")
    VALS = {"--cases": ("cases.json", "cases.json"),
            "--receipt": ("receipt.json", "receipt2.json"),
            "--fixture": ("fixture.bin", "fixture2.bin"),
            "--job": ("other-fixture", "fixture-001"),
            "--kind": ("word", "excel"),
            "--marker": ("PAPER-113", "PAPER-999")}

    def run_main(self, argv):
        buf, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdout", buf), mock.patch("sys.stderr", err):
            code = ck.main(argv)
        return code, buf.getvalue().strip()

    def base_single(self):
        return ["--receipt", "receipt.json", "--fixture", "fixture.bin",
                "--job", "fixture-001", "--kind", "word", "--marker", "PAPER-113"]

    def test_each_flag_both_orders_and_same_value(self):
        for flag in self.FLAGS:
            a, b = self.VALS[flag]
            for first, second in ((a, b), (b, a), (b, b)):
                for eq1, eq2 in ((False, False), (True, False), (False, True), (True, True)):
                    t1 = [flag + "=" + first] if eq1 else [flag, first]
                    t2 = [flag + "=" + second] if eq2 else [flag, second]
                    argv = self.base_single() + t1 + t2
                    with self.subTest(flag=flag, order=(first, second), eq=(eq1, eq2)):
                        self.assertEqual(self.run_main(argv),
                                         (2, "outcome=invalid reason=repeated_argument"))

    def test_cases_mode_repeated_fixture(self):
        self.assertEqual(self.run_main(["--cases", "cases.json", "--fixture", "fixture.bin",
                                        "--fixture=fixture.bin"]),
                         (2, "outcome=invalid reason=repeated_argument"))

    def test_prefix_abbreviation_rejected(self):
        for ab in ("--jo", "--jo=other-fixture", "--rec", "--fi", "--ki", "--ma", "--ca"):
            with self.subTest(ab=ab):
                code, out = self.run_main(self.base_single() + [ab, "x"])
                self.assertEqual(code, 2)
                self.assertNotIn("synthetic_consistent", out)

    def test_repeat_detected_before_files_opened(self):
        with mock.patch("builtins.open", side_effect=AssertionError("opened")) as op:
            code, out = self.run_main(self.base_single() + ["--job", "other-fixture"])
            self.assertEqual((code, out), (2, "outcome=invalid reason=repeated_argument"))
            op.assert_not_called()

    def test_single_use_still_works(self):
        code, out = self.run_main(["--cases", os.path.join(HERE, "cases.json"),
                                   "--fixture", os.path.join(HERE, "fixture.bin")])
        self.assertEqual(code, 0)

if __name__ == "__main__":
    unittest.main(verbosity=2)


