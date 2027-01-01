"""Cognition #43 bytes, disposable test-only DSSE and existing Registry trust fixtures."""
from copy import deepcopy
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from uuid import uuid4

from securesystemslib.signer import CryptoSigner
from catalog_contract import AdmissionError, verify_preview_artifact
import producer_build as build
from proposal import digest, encode_proposal as encode, parse
from provenance_fixture import sign_statement
import test_catalog_preview as preview
from tools import foundation_intake as intake
from tools.release_ledger import LedgerError

REPORT, REPO, REFERENCE, TOOLS, PROOFS = map(Path, sys.argv[1:6])
ARGS = REPORT, REPO, REFERENCE, TOOLS, PROOFS


class Foundation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        preview.AdmissionTests.setUpClass()
        cls.addClassCleanup(preview.AdmissionTests.doClassCleanups)
        x = cls.x = preview.AdmissionTests()
        cls.addClassCleanup(x.doCleanups)
        x.setUp()
        x.reserve()
        cls.prior = x.view()
        cls.local = intake.review(*ARGS)
        cls.materials = encode(cls.local["materials"])
        cls.key = CryptoSigner.generate_ed25519()

    def signed(self, signer=None, mutate=None):
        signer = signer or self.key
        policy = encode(dict(schema_version=build.POLICY, builder_id="https://example.invalid/builders/test",
                            builder_keyid=signer.public_key.keyid, builder_public_key=signer.public_key.keyval["public"],
                            materials_sha256=digest(self.materials), grants_authority=False))
        claim = build.statement(policy, self.materials, str(uuid4()))
        if mutate:
            mutate(claim)
        return (policy, digest(policy), sign_statement(claim, signer), self.x.writer_cache, preview.NAMESPACE)

    def test_real_unsigned_producer_and_no_false_admission(self):
        r = self.local
        self.assertEqual(r["materials"]["source_count"], 57)
        self.assertEqual(r["materials"]["artifact"]["size_bytes"], 268884)
        self.assertEqual(r["verified_publishers"], 6)
        self.assertTrue(r["dependency_publishers_verified"])
        self.assertFalse(r["builder_signature_verified"] or r["producer_admitted"] or r["installable"])
        self.assertIsNone(r["candidate_policy_sha256"])
        self.assertEqual(r["release_admission"], "HOLD")
        self.assertIn("AUTHENTICATED_BUILDER_REQUIRED", r["reasons"])
        self.assertNotIn("rgd_cognition", sys.modules)

    def test_disposable_signature_cannot_reuse_another_reservation(self):
        signed = intake.review(*ARGS, builder=self.signed())
        self.assertTrue(signed["builder_signature_verified"])
        self.assertIsNotNone(signed["candidate_policy_sha256"])
        self.assertFalse(signed["builder_review"]["build_execution_independently_verified"])
        self.assertFalse(signed["publication_committed"] or signed["producer_admitted"])
        self.assertIn("CLI_EXT_MAPPING_REQUIRED", signed["reasons"])
        self.assertIn("PRODUCER_RELEASE_APPROVAL_REQUIRED", signed["reasons"])
        self.assertIn("REGISTRY_APPROVAL_REQUIRED", signed["reasons"])
        admission = parse(self.prior)["entries"][0]["admission"]
        with self.assertRaisesRegex(AdmissionError, "ARTIFACT_BYTES_MISMATCH"):
            verify_preview_artifact(admission, REFERENCE.read_bytes())
        self.assertEqual(self.x.view(), self.prior)

    def test_wrong_signer_policy_and_signed_target(self):
        inputs, _ = intake._inputs(*ARGS[:4])
        policy, pin, signature, *_ = self.signed()
        bad = self.signed(CryptoSigner.generate_ed25519())[2]
        changed = self.signed(mutate=lambda c: c["subject"].pop())[2]
        target = self.signed(mutate=lambda c: c["predicate"]["buildDefinition"][
            "externalParameters"]["target"].update(python="3.12.16"))[2]
        for p, dsse in ((digest(b"substitute"), signature), (pin, bad), (pin, changed),
                        (pin, target), (pin, b"{}")):
            with self.subTest(pin=p), self.assertRaises(ValueError):
                build.verify(**inputs, policy_raw=policy, policy_sha256=p, attestation_raw=dsse)
        with self.assertRaisesRegex(ValueError, "PRODUCER_POLICY"):
            build.verify(**dict(inputs, handoff=b"other"), policy_raw=policy, policy_sha256=pin,
                         attestation_raw=signature)

    def test_role_reuse_is_denied(self):
        for role in ("publisher", "targets"):
            with self.subTest(role=role), self.assertRaisesRegex(LedgerError, "BUILDER_ROLE_KEY_REUSE"):
                intake.review(*ARGS, builder=self.signed(self.x.catalog.keys[role]))
        self.assertEqual(self.x.view(), self.prior)

    def test_unsigned_inventory_drift_and_wrong_scope(self):
        raw = (REPORT / "wheel-inventory.json").read_bytes()
        doc = parse(raw)
        inputs, _ = intake._inputs(*ARGS[:4])
        _, evidence = build.review(**inputs)
        wheels = {**inputs["dependencies"], intake.ROOT: inputs["wheel"]}
        altered = deepcopy(doc["wheels"])
        altered[0]["requires_dist"] = ["other==1"]
        for updates in (dict(wheels=altered), dict(wheels=doc["wheels"][:-1]),
                        dict(target="knowledge"), dict(core_source_commit="f" * 40),
                        dict(python="3.12.16"), dict(libc=["glibc", "2.15"]), dict(admission="APPROVED")):
            with self.subTest(fields=updates.keys()), self.assertRaises(AdmissionError):
                intake._inventory(encode(dict(doc, **updates)), parse(evidence), wheels)

    def test_reject_foreign_bundle_or_substituted_tools(self):
        with tempfile.TemporaryDirectory() as work:
            folder, tools = Path(work) / "report", Path(work) / "tools"
            shutil.copytree(REPORT, folder)
            shutil.copytree(TOOLS, tools)
            for name in ("source-commit.txt", "source-tree.txt", "build-wheel-sha256.txt", "requirements.lock"):
                with self.subTest(name=name), self.assertRaises(AdmissionError):
                    (folder / name).write_bytes((REPORT / name).read_bytes() + b"\n")
                    intake._inputs(folder, REPO, REFERENCE, tools)
                shutil.copyfile(REPORT / name, folder / name)
            extra = folder / "wheelhouse/extra.whl"
            extra.write_bytes(b"extra")
            with self.assertRaises(AdmissionError):
                intake._inputs(folder, REPO, REFERENCE, tools)
            extra.unlink()
            root = folder / "wheelhouse" / intake.ROOT
            root.unlink()
            root.symlink_to(REFERENCE.absolute())
            with self.assertRaisesRegex(AdmissionError, "C1_FILE"):
                intake._inputs(folder, REPO, REFERENCE, tools)
            next(tools.iterdir()).write_bytes(b"other")
            with self.assertRaisesRegex(AdmissionError, "C1_TOOL_BYTES"):
                intake._inputs(REPORT, REPO, REFERENCE, tools)

    def test_missing_publisher_rejects_signed_request(self):
        with tempfile.TemporaryDirectory() as empty, self.assertRaises(FileNotFoundError):
            intake.review(*ARGS[:4], Path(empty), builder=self.signed())
        self.assertEqual(self.x.view(), self.prior)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
