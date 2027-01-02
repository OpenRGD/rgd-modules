"""Actual Profile #9, ephemeral TUF/DSSE keys and existing Registry verifier."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

import application_build
import producer_build
from proposal import digest,encode_proposal as encode,parse
from provenance_fixture import sign_statement
from securesystemslib.signer import CryptoSigner
from test_trusted_review import CatalogFixture
from tools import application_owner_approval as approval
import application_source_resolution as source_cases

OUT=Path(os.environ["APP_OWNER_REPORT"])
MODULE="org.example.profile"
NAMESPACE="org.example"


class ApplicationOwnerApproval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source_cases.ApplicationSourceResolution.setUpClass()
        cls.inputs=source_cases.ApplicationSourceResolution.inputs
        cls.identity=approval.propose_identity(source_inputs=cls.inputs)
        material,_=application_build.review(**approval.build_inputs(cls.inputs))
        cls.builder=CryptoSigner.generate_ed25519()
        cls.policy=encode(dict(schema_version=producer_build.POLICY,
            builder_id="https://example.invalid/builders/application-owner-review",
            builder_keyid=cls.builder.public_key.keyid,
            builder_public_key=cls.builder.public_key.keyval["public"],
            materials_sha256=digest(material),grants_authority=False))
        cls.attestation=sign_statement(application_build.statement(cls.policy,material,str(uuid4())),cls.builder)
        cls.prepared=approval.prepare(module_id=MODULE,namespace=NAMESPACE,
            source_inputs=cls.inputs,policy_raw=cls.policy,policy_sha256=digest(cls.policy),
            attestation_raw=cls.attestation)
        cls.decision=cls.prepared["decision"]

    def setUp(self):
        self.catalog=CatalogFixture()
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cache=Path(self.temp.name)

    def verify(self,*,top=None,child=None,version=1,bootstrap=True,**options):
        rp,pp=approval.decision_paths(MODULE)
        files=self.catalog.bundle(None,version=version,
            cli=(self.prepared["proposal"],self.prepared["review"],None),
            extra_targets={rp:self.decision} if top is None else top,
            publisher_targets={pp:self.decision} if child is None else child,
            **options)["metadata_files"]
        owner=approval.OwnerSelection(MODULE,NAMESPACE,digest(self.decision),
            digest(self.policy),digest(self.catalog.bootstrap),digest(files["timestamp.json"]))
        return approval.verify(owner,source_inputs=self.inputs,policy_raw=self.policy,
            attestation_raw=self.attestation,decision_raw=self.decision,
            metadata_files=files,cache_dir=self.cache,
            bootstrap=self.catalog.bootstrap if bootstrap else None)

    def test_exact_identity_and_two_independent_signatures(self):
        manifest=parse(self.identity["manifest"])
        self.assertEqual(manifest["module_id"],"org.openrgd.profile")
        self.assertEqual(manifest["module_version"],"0.1.0")
        self.assertEqual(manifest["functional_roles"],["model_tooling","operator_interface"])
        self.assertEqual(manifest["command_facades"],[])
        self.assertFalse(manifest["grants_authority"])
        self.assertEqual(parse(self.identity["proposal"])["artifact_commitments"][0]["sha256"],approval.ROOT_SHA)
        doc=parse(self.verify())
        for key in ("publisher_decision_verified","registry_decision_verified","builder_signature_verified","builder_key_separation_verified"):
            self.assertIs(doc[key],True)
        self.assertEqual(doc["alternative_candidate_reviews_authenticated"],7)
        self.assertTrue(doc["held_candidate_review_authenticated"])
        self.assertEqual(doc["release"],"HOLD")
        for key in ("independent_companion_builder_verified","registry_admitted","publication_committed","installable","grants_authority"):
            self.assertIs(doc[key],False)
        # Deliver only unsigned proposed real identity and clearly isolated
        # test review. Do not export ephemeral keys or a simulated production approval.
        OUT.mkdir(exist_ok=True,parents=True)
        for key in ("manifest","proposal","resolution"):
            (OUT/("profile-"+key+".json")).write_bytes(self.identity[key])
        for name,raw in self.identity["descriptors"].items():
            dest=OUT/"descriptors"/name
            dest.parent.mkdir(exist_ok=True,parents=True)
            dest.write_bytes(raw)
        (OUT/"disposable-owner-review.json").write_bytes(encode(doc))
        print("APPLICATION_DUAL_OWNER_REVIEW_PASS",digest(self.identity["proposal"]),"7 candidate choices; publication HOLD")

    def test_differing_or_missing_decisions_are_refused(self):
        rp,pp=approval.decision_paths(MODULE)
        # Each case receives a fresh isolated root cache. Even valid signatures
        # over different bytes must not be joined into an approval.
        for top,child in (({},None),(None,{}),({rp:self.decision+b" "},None),
                          (None,{pp:self.decision+b" "})):
            with self.subTest(top=top is not None,child=child is not None):
                with tempfile.TemporaryDirectory() as tmp:
                    self.cache=Path(tmp)
                    with self.assertRaises(ValueError):
                        self.verify(top=top,child=child)

    def test_same_role_key_and_builder_role_reuse_refused(self):
        with self.assertRaises(ValueError):
            self.verify(shared_key=True)
        self.catalog=CatalogFixture()
        self.catalog.keys["publisher"]=self.builder
        with tempfile.TemporaryDirectory() as tmp:
            self.cache=Path(tmp)
            with self.assertRaises(ValueError):
                self.verify()


if __name__=="__main__":
    unittest.main(verbosity=2)
