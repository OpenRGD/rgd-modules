"""Replay both real artifacts with disposable builders and an isolated TUF cache."""
import os
from pathlib import Path
import tempfile
import unittest

import application_provenance as builds
from application_source_resolution import inputs, WORK, OUT
from conformance_provenance import disposable, inputs as build_inputs
from proposal import digest, encode_proposal as encode, parse
from test_trusted_review import CatalogFixture, NAMESPACE
from tools import application_intake as intake, application_provenance_review as tool
from tools.review_trusted_candidate import BASE, MemoryMetadata, Updater

UNSIGNED = "sha256:1b133acf6a5041dd5e5af03c7f0ef77dcf265dcf8d1fc8841743ff09559d5aa0"


class PairedReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        origin = Path(os.environ["APP_ORIGIN"])
        cls.args = dict(source_inputs=inputs(), origin_raw=(origin / "annotated-doc.origin-review.json").read_bytes(),
                        proof_raw=(origin / "annotated-doc.provenance.json").read_bytes())
        cls.pair = builds.materials_for(**build_inputs())
        cls.pins, cls.proofs = disposable(cls.pair)
        cls.tuf = CatalogFixture()
        cli = (b"{}", encode(dict(module_id="org.example.review", module_version="0.1.0")), None)
        files = cls.tuf.bundle({}, cli=cli)["metadata_files"]
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.cache = Path(temp.name)
        updater = Updater(temp.name, BASE, fetcher=MemoryMetadata(files), bootstrap=cls.tuf.bootstrap)
        updater.refresh()
        cls.unsigned = tool.review(**cls.args, policy_pins=None, proofs=None)
        cls.checked = tool.review(**cls.args, policy_pins=cls.pins, proofs=cls.proofs,
                                  cache=cls.cache, namespace=NAMESPACE)

    def test_pinned_public_evidence(self):
        self.assertEqual(digest(self.unsigned), UNSIGNED)
        report = parse(self.unsigned)
        self.assertFalse(report["both_signatures_verified"])
        self.assertIsNone(report["role_check_namespace"])
        self.assertEqual(report["historical_publisher"]["filename"], "annotated_doc-0.0.4-py3-none-any.whl")
        self.assertEqual(report["source_matched_count"], 7)
        self.assertEqual(report["held_document_count"], 1)
        self.assertEqual(report["resolution_sha256"], tool.RESOLUTION)
        print("APPLICATION_REGISTRY_UNSIGNED", UNSIGNED)

    def test_disposable_pair_cannot_clear_hold(self):
        report = parse(self.checked)
        self.assertTrue(report["both_signatures_verified"] and report["role_key_separation_checked"])
        self.assertEqual(report["role_check_namespace"], NAMESPACE)
        self.assertEqual(report["alternative_approval_count"], 0)
        self.assertEqual(report["release"], "HOLD")
        for field in ("operational_builders_approved", "dependency_publishers_verified", "held_documents_approved",
                      "grants_authority", "registry_admitted", "installable_by_manager", "publication_committed",
                      "namespace_delegation_approved"):
            self.assertIs(report[field], False)
        original = parse(self.unsigned)
        for key in ("provenance_sha256", "both_signatures_verified", "role_check_namespace", "role_key_separation_checked"):
            self.assertNotEqual(report.pop(key), original.pop(key))
        self.assertEqual(report, original)

    def test_builder_overlap_with_catalog_or_publisher(self):
        for role in builds.ROLES:
            for key in ("root", "targets", "snapshot", "timestamp", "publisher"):
                keys = dict.fromkeys(builds.ROLES, self.tuf.keys["other"])
                keys[role] = self.tuf.keys[key]
                pins, proofs = disposable(self.pair, signers=keys)
                with self.subTest(role=role, key=key), self.assertRaisesRegex(ValueError, "BUILDER_ROLE_KEY_REUSE"):
                    tool.check_roles(pins, proofs, cache=self.cache, namespace=NAMESPACE)

    def test_missing_cache_unknown_role_and_changed_pin(self):
        for cache, namespace in ((None, NAMESPACE), (self.cache, "org.missing"), (self.cache, None)):
            with self.assertRaises(ValueError):
                tool.check_roles(self.pins, self.proofs, cache=cache, namespace=namespace)
        with self.assertRaisesRegex(ValueError, "APPLICATION_POLICY_DRIFT"):
            tool.check_roles(dict(self.pins, companion=self.pins["application"]), self.proofs,
                             cache=self.cache, namespace=NAMESPACE)

    def test_publisher_input_substitution(self):
        wheels = self.args["source_inputs"]["intake_inputs"]["wheels"]
        for field in ("origin_raw", "proof_raw"):
            data = {k: self.args[k] for k in ("origin_raw", "proof_raw")}
            data[field] += b" "
            with self.assertRaisesRegex(ValueError, "APPLICATION_ORIGIN"):
                tool._publisher(wheels, **data)

    def test_transfer_for_manager_conformance_only(self):
        tech = intake.review(**self.args["source_inputs"]["intake_inputs"])
        resolution = (OUT / "alternative-dependency-resolution.json").read_bytes()
        self.assertEqual(digest(tech), parse(self.checked)["registry_review_sha256"])
        self.assertEqual(digest(resolution), tool.RESOLUTION)
        self.assertEqual(digest(self.unsigned), UNSIGNED)
        if os.environ.get("EMIT_APPLICATION_PAIR") == "1":
            out = WORK / "test-builds"
            out.mkdir(mode=0o700)
            for role, proof in self.proofs.items():
                for kind, raw in proof.items():
                    (out / (role + "." + kind)).write_bytes(raw)
            (out / "pins.json").write_bytes(encode(dict(policy_pins=self.pins, registry_sha256=digest(self.checked))))
            (out / "paired.json").write_bytes(self.checked)
            (out / "technical.json").write_bytes(tech)
            (out / "resolution.json").write_bytes(resolution)
            (out / "unsigned.json").write_bytes(self.unsigned)
            (OUT / "application-provenance-review.json").write_bytes(self.unsigned)
            (OUT / "companion-materials.json").write_bytes(self.pair["companion"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
