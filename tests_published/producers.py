"""Registry admission and separate R04 preflight using exact public producer inputs."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from catalog_contract import AdmissionError
import dependency_origin as origin
import provenance_fixture
from wheel_inspection import read_archive
from proposal import digest, parse
from published_release import select_published, validate_pair
import test_catalog_preview as preview
from test_publication import prepare, signed_view
from test_release_ledger import CAT
from test_target_review import OWNER, source
from tools.producer_release import assess_distribution, assess_service, prepare_policy, publish_producer
from tools.published_catalog import initialize_publications, outbox, reconcile

PERIPH, WORK, PROOFS, R04, COG = map(Path, sys.argv[1:6])
PROFILE = (R04 / "reviews/periph-host.json").read_bytes()
PIN = "sha256:f8adfd11ee11cf3f5445c77e79b43c1b0bae72cdc43c71e29c942b4ef9b8b857"
WHEELS = {p.name: p.read_bytes() for p in (WORK / "deps").iterdir()}


def public(wheels):
    records = Path(origin.__file__).with_name("reviews") / "dependencies.json"
    pins = [r for r in parse(records.read_bytes()) if r["filename"] in wheels]
    return pins, {r["filename"]: (PROOFS / (r["filename"] + ".json")).read_bytes() for r in pins}


class ServiceReview(unittest.TestCase):
    def test_pinned_service_is_blocked_before_reservation(self):
        path, = (WORK / "root").glob("*.whl")
        args = (PERIPH, PROFILE, PIN, path.name, path.read_bytes(), "3.12.16", WHEELS, *public(WHEELS))
        candidate, report = assess_service(*args)
        self.assertEqual(report["profile_result"], "PACKAGE_BYTES_MATCH")
        self.assertEqual(len(report["verified"]), 5)
        self.assertEqual(len(report["missing"]), 3)
        self.assertIn("DEPENDENCY_PUBLISHERS_REQUIRED", report["reasons"])
        self.assertIn("SCRIPT_MAPPING_REQUIRED", report["reasons"])
        self.assertFalse(report["producer_admitted"] or report["publication_committed"])
        self.assertEqual(candidate.producer_lock, (PERIPH / "requirements-host.lock.txt").read_bytes())
        policy = origin.owner_policy(digest(OWNER), [(digest(candidate.target.evidence),
                                      digest(candidate.producer_lock), public(WHEELS)[0])])
        # No reserved release exists. The incomplete set already fails before selection.
        with self.assertRaisesRegex(ValueError, "ORIGIN_INCOMPLETE"):
            prepare_policy(None, None, path.read_bytes(), policy, digest(policy), [candidate])
        with self.assertRaisesRegex(AdmissionError, "SERVICE_TARGET"):
            assess_service(*args[:5], "3.10.22", *args[6:])


class FoundationReview(unittest.TestCase):
    def test_exact_converged_candidate(self):
        lock = Path(__file__).with_name("cognition-43-foundation.lock").read_bytes()
        self.assertEqual(lock, (WORK / "observed/requirements.lock").read_bytes())
        self.assertEqual(digest(lock), "sha256:3980049dc0024fcb32edfc1fa4674e04b1181002e4dc744d3c2cb95da326a67f")
        directory = WORK / "foundation"
        path, = directory.glob("rgd_cognition-*.whl")
        root = path.read_bytes()
        source = COG / "src"
        schemas = {p.relative_to(source).as_posix(): p.read_bytes()
                   for p in (source / "rgd_cognition/schemas").glob("*.json")}
        self.assertEqual(len(schemas), 7)
        self.assertEqual(schemas, {n: v for n, v in read_archive(root).items() if "/schemas/" in n})
        wheels = {p.name: p.read_bytes() for p in directory.iterdir() if p != path}
        candidate, report = assess_distribution(path.name, root, "3.10.22", lock, wheels, *public(wheels),
                                                license_sha256=digest((COG / "LICENSE").read_bytes()))
        self.assertEqual(len(report["verified"]), 6)
        self.assertTrue(report["dependency_publishers_verified"])
        self.assertFalse(report["producer_admitted"] or report["publication_committed"])
        pins, proofs = public(wheels)
        policy = origin.owner_policy(digest(OWNER), [(report["evidence_sha256"], digest(lock), pins)])
        verified = origin.verify(policy, digest(policy), candidate.target.evidence, lock, root,
                                 candidate.target.lock, wheels, proofs)
        self.assertEqual(verified["verified"], report["verified"])
        rpds, = [r for r in pins if r["filename"].startswith("rpds_py-")]
        self.assertNotEqual(rpds["subject"], rpds["filename"])
        wrong = dict(rpds, subject=rpds["filename"])
        with self.assertRaises(ValueError):
            origin.inspect_publishers(wheels, [wrong if r == rpds else r for r in pins], proofs)
        with self.assertRaises(ValueError):
            origin.project_lock(path.name, root, lock.replace(b"rgd-cognition==", b"rgd-cognition[knowledge]=="))


class SignedRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(provenance_fixture, "build_fixture", partial(source, requirement="attrs==26.1.0")):
            preview.AdmissionTests.setUpClass()
        cls.addClassCleanup(preview.AdmissionTests.doClassCleanups)

    def setUp(self):
        x = self.x = preview.AdmissionTests()
        self.addCleanup(x.doCleanups)
        x.setUp()
        x.reserve()
        self.floor = initialize_publications(x.ledger, x.manifests)
        pair = validate_pair(*self.floor, CAT, x.lid)
        root = x.inputs["artifact_bytes"]["wheel"]
        wheels = {k: v for k, v in WHEELS.items() if k.startswith("attrs-")}
        pins, proofs = public(wheels)
        lock, = [l for l in (PERIPH / "requirements-host.lock.txt").read_bytes().splitlines(True)
                 if l.startswith(b"attrs==")]
        row = f"openrgd-trust-probe==0.1.0 --hash={digest(root)}\n".encode()
        self.candidate, report = assess_distribution(x.inputs["filename"], root, "3.12.16",
                                                     row + lock, wheels, pins, proofs)
        self.assertTrue(report["dependency_publishers_verified"])
        self.assertFalse(report["producer_admitted"])
        self.owner = origin.owner_policy(digest(OWNER), [(report["evidence_sha256"],
                                         report["producer_lock_sha256"], pins)])
        release = prepare_policy(pair, x.key, root, self.owner, digest(self.owner), [self.candidate])
        self.args = prepare(x.ledger, x.manifests, self.floor, x.key, x.inputs, x.prov,
                            x.writer_cache, x.catalog, release_policy_raw=release)
        self.args.update(owner_policy_raw=self.owner, owner_policy_sha256=digest(self.owner),
                         candidates=[self.candidate])

    def test_existing_tuf_decision_and_readback(self):
        x = self.x
        receipt = publish_producer(**self.args)
        self.assertEqual(receipt, publish_producer(**self.args))
        raw = outbox(x.ledger, x.manifests, prior=self.floor)
        signed = signed_view(x.catalog, x.inputs, raw, x.reader_cache)
        pair = reconcile(x.ledger, x.manifests, floor=self.floor, **signed)
        self.assertEqual(select_published(pair, *x.key)[1], receipt)
        self.assertEqual(receipt["approval"]["release_policy_sha256"], digest(self.args["release_policy_raw"]))
        self.assertFalse(receipt["grants_authority"] or receipt["installable"])

    def test_origin_drift_never_commits(self):
        c = self.candidate
        for changes in (dict(owner_policy_sha256=digest(b"other")), dict(candidates=[]),
                        dict(candidates=[c, c]), dict(candidates=[replace(c, proofs={})]),
                        dict(candidates=[replace(c, producer_lock=c.producer_lock + b"\n")]),
                        dict(approval_raw=b"{}")):
            with self.subTest(field=changes.keys()), self.assertRaises((ValueError, AdmissionError)):
                publish_producer(**dict(self.args, **changes))
        self.assertEqual(outbox(self.x.ledger, self.x.manifests, prior=self.floor), self.floor)
        self.x.dispose("WITHDRAW", 1)
        with self.assertRaises(AdmissionError):
            publish_producer(**self.args)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
