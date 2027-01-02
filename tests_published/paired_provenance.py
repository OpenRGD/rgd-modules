"""Replay both real artifacts with disposable builders and an isolated TUF cache."""
import os
from pathlib import Path
import tempfile
import unittest

import application_provenance as builds
import application_source_resolution as cases
from application_source_resolution import WORK, OUT
from conformance_provenance import disposable, inputs as build_inputs
from proposal import digest, encode_proposal as encode, parse
from test_trusted_review import CatalogFixture, NAMESPACE
from tools import application_intake as intake, application_provenance_review as tool
from tools import application_owner_approval as approval

UNSIGNED = "sha256:1b133acf6a5041dd5e5af03c7f0ef77dcf265dcf8d1fc8841743ff09559d5aa0"


class PairedReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        origin = Path(os.environ["APP_ORIGIN"])
        cases.ApplicationSourceResolution.setUpClass()
        cls.args = dict(source_inputs=cases.ApplicationSourceResolution.inputs, origin_raw=(origin / "annotated-doc.origin-review.json").read_bytes(),
                        proof_raw=(origin / "annotated-doc.provenance.json").read_bytes())
        cls.pair = builds.materials_for(**build_inputs())
        cls.pins, cls.proofs = disposable(cls.pair)
        cls.tuf = CatalogFixture()
        module = "org.example.profile"
        app = cls.proofs["application"]
        draft = approval.prepare(module_id=module, namespace=NAMESPACE, source_inputs=cls.args["source_inputs"],
                                 policy_raw=app["policy"], policy_sha256=cls.pins["application"],
                                 attestation_raw=app["attestation"])
        rp, pp = approval.decision_paths(module)
        files = cls.tuf.bundle(None, cli=(draft["proposal"], draft["review"], None),
                               extra_targets={rp: draft["decision"]},
                               publisher_targets={pp: draft["decision"]})["metadata_files"]
        cls.owner = approval.OwnerSelection(module, NAMESPACE, digest(draft["decision"]), cls.pins["application"],
                                            digest(cls.tuf.bootstrap), digest(files["timestamp.json"]))
        cls.owner_inputs = dict(decision_raw=draft["decision"], metadata_files=files, bootstrap=cls.tuf.bootstrap)
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.cache = Path(temp.name)
        cls.unsigned = tool.review(**cls.args, policy_pins=None, proofs=None)
        cls.checked = tool.review(**cls.args, policy_pins=cls.pins, proofs=cls.proofs,
                                  cache=cls.cache, owner=cls.owner, owner_inputs=cls.owner_inputs)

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
        owner = report.pop("candidate_owner_review")
        self.assertEqual(owner["decision_sha256"], self.owner.decision_sha256)
        self.assertEqual(owner["trusted_root_sha256"], self.owner.root_sha256)
        self.assertTrue(owner["publisher_decision_verified"] and owner["registry_decision_verified"])
        self.assertIs(owner["independent_companion_builder_verified"], False)
        self.assertFalse(owner["grants_authority"])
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

    def test_cannot_join_another_valid_application_attestation(self):
        pins, proofs = disposable(self.pair)
        with self.assertRaisesRegex(ValueError, "APPLICATION_OWNER_SELECTION"):
            tool.review(**self.args, policy_pins=pins, proofs=proofs, cache=self.cache, owner=self.owner,
                        owner_inputs=self.owner_inputs)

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
