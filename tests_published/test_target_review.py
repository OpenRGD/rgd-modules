"""One real signed Registry decision over two exact target selections."""
from dataclasses import replace
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from catalog_contract import AdmissionError
import provenance_fixture
from proposal import digest, parse
from published_release import select_published, validate_pair
from target_evidence import candidate_lock, generate, select
import test_catalog_preview as preview
from test_publication import prepare, signed_view
from test_release_ledger import CAT
from tools.published_catalog import initialize_publications, outbox, reconcile
from tools.target_review import TargetReview, publish_reviewed, review_policy
from trust_fixture import build_fixture

OWNER = b"Registry test owner, target policy v1"


def source(root, requirement="packaging==25.0"):
    inputs = build_fixture(root)
    path = Path(root) / "producer/pyproject.toml"
    extra = f'requires-python = ">=3.10"\ndependencies = ["{requirement}"]\n'
    path.write_text(path.read_text().replace("[project]\n", "[project]\n" + extra))
    return inputs


class TargetPublication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(provenance_fixture, "build_fixture", source):
            preview.AdmissionTests.setUpClass()
        cls.addClassCleanup(preview.AdmissionTests.doClassCleanups)

    def setUp(self):
        x = self.x = preview.AdmissionTests()
        self.addCleanup(x.doCleanups)
        x.setUp()
        x.reserve()
        self.floor = initialize_publications(x.ledger, x.manifests)
        self.pair = validate_pair(*self.floor, CAT, x.lid)
        self.root = x.inputs["artifact_bytes"]["wheel"]
        dep, = Path(os.environ["RGD_TOOL_WHEELS"]).glob("packaging-25.0-*.whl")
        wheels = {dep.name: dep.read_bytes()}
        lock = candidate_lock(wheels)
        self.targets = [TargetReview(py, lock, wheels, generate(
            x.inputs["filename"], self.root, py, lock, wheels)) for py in ("3.12.16", "3.10.22")]
        self.policy = review_policy(self.pair, x.key, self.root, OWNER, self.targets)
        self.args = prepare(x.ledger, x.manifests, self.floor, x.key, x.inputs, x.prov,
                            x.writer_cache, x.catalog, release_policy_raw=self.policy)

    def test_decision_survives_authenticated_read(self):
        x = self.x
        self.assertEqual(self.policy, review_policy(self.pair, x.key, self.root, OWNER,
                                                  list(reversed(self.targets))))
        receipt = publish_reviewed(owner_policy_raw=OWNER, targets=self.targets, **self.args)
        self.assertEqual(receipt, publish_reviewed(owner_policy_raw=OWNER, targets=self.targets, **self.args))
        raw = outbox(x.ledger, x.manifests, prior=self.floor)
        signed = signed_view(x.catalog, x.inputs, raw, x.reader_cache)
        pair = reconcile(x.ledger, x.manifests, floor=self.floor, **signed)
        _, current = select_published(pair, *x.key)
        self.assertEqual(current, receipt)
        for t in self.targets:
            self.assertEqual(select(self.policy, current["approval"], digest(OWNER), t.python),
                             digest(t.evidence))
        self.assertFalse(current["installable"] or current["grants_authority"])
        self.assertEqual(len(parse(self.policy)["selections"]), 2)

    def test_replay_rejects_changes_before_write(self):
        a, b = self.targets
        for changes in ([], [a], [b, b], [replace(a, lock=a.lock + b"\n"), b],
                        [replace(a, wheels={}), b], [replace(a, evidence=b.evidence), b]):
            with self.subTest(count=len(changes)), self.assertRaises((ValueError, AdmissionError)):
                publish_reviewed(owner_policy_raw=OWNER, targets=changes, **self.args)
        with self.assertRaises(AdmissionError):
            review_policy(self.pair, self.x.key, self.root + b"x", OWNER, self.targets)
        with self.assertRaises(AdmissionError):
            publish_reviewed(owner_policy_raw=OWNER + b"x", targets=self.targets, **self.args)
        self.assertEqual(outbox(self.x.ledger, self.x.manifests, prior=self.floor), self.floor)

    def test_stale_selection_cannot_publish(self):
        self.x.dispose("WITHDRAW", 1)
        with self.assertRaises(AdmissionError):
            publish_reviewed(owner_policy_raw=OWNER, targets=self.targets, **self.args)
        raw = outbox(self.x.ledger, self.x.manifests, prior=self.floor)
        self.assertEqual(parse(raw[1])["publications"], [])
