"""Real Profile closure through the stock writer. Only temporary org.example signers."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

import application_source_resolution as cases
from catalog_contract import AdmissionError
from proposal import digest, encode_proposal as encode, parse
from published_release import TARGET, approval_bytes, select_published, validate_pair
from test_release_ledger import CAT, control, fixture_policy, reserve_request
from test_trusted_review import CatalogFixture, NAMESPACE
from tools import application_owner_approval as owners
from tools import application_publication as app
from tools.catalog_preview_client import TARGET as PREVIEW
from tools.publication_authority import approval_path, producer_path
from tools.published_catalog import initialize_publications, outbox, publish, reconcile
from tools.release_ledger import CandidateLedger, LedgerError
from tools.review_trusted_candidate import BASE, MemoryMetadata

KEY = ("org.example.profile", "0.1.0")
WORK = Path(os.environ["APP_WORK"])
PAIR = WORK / "test-builds"


class Publication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases.ApplicationSourceResolution.setUpClass()
        cls.source = cases.ApplicationSourceResolution.inputs
        cls.proofs = {role: {name: (PAIR / (role + "." + name)).read_bytes()
                             for name in ("policy", "attestation")} for role in ("application", "companion")}
        cls.pins = parse((PAIR / "pins.json").read_bytes())["policy_pins"]
        application = cls.proofs["application"]
        cls.builder = dict(policy_raw=application["policy"], attestation_raw=application["attestation"])
        cls.draft = owners.prepare(module_id=KEY[0], namespace=NAMESPACE, source_inputs=cls.source,
                                   policy_sha256=cls.pins["application"], **cls.builder)
        cls.material = dict(source_inputs=cls.source, manifest_raw=cls.draft["manifest"],
                            descriptor_bytes=cls.draft["descriptors"], producer=(WORK / "producer-materials.json").read_bytes())
        cls.binding = app.prepare_binding(**cls.material, namespace=NAMESPACE, decision_sha256=digest(cls.draft["decision"]),
                                          policy_pins=cls.pins, proofs=cls.proofs)
        cls.manifests = {KEY: cls.draft["manifest"]}

    def metadata(self, version, *, top=None, child=None):
        rp, pp = owners.decision_paths(KEY[0])
        rb, pb = app.binding_paths(*KEY)
        registry = {rp: self.draft["decision"], rb: self.binding, **(top or {})}
        delegated = {pp: self.draft["decision"], pb: self.binding, **(child or {})}
        return self.catalog.bundle(None, version=version, cli=(self.draft["proposal"], self.draft["review"], None),
            extra_targets={k: v for k, v in registry.items() if v is not None},
            publisher_targets={k: v for k, v in delegated.items() if v is not None})["metadata_files"]

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.catalog = CatalogFixture()
        self.ledger = CandidateLedger.initialize(self.root / "private.sqlite", CAT, str(uuid4()))
        self.floor = initialize_publications(self.ledger, {})
        self.request = reserve_request(self.ledger.ledger_id, self.draft["proposal"], self.draft["review"])
        self.cache = self.root / "review"
        self.reader = self.root / "reader"
        self.cache.mkdir(mode=0o700)
        self.reader.mkdir(mode=0o700)

    def args(self, **options):
        meta = self.metadata(1, **options)
        origin = Path(os.environ["APP_ORIGIN"])
        owner = owners.OwnerSelection(KEY[0], NAMESPACE, digest(self.draft["decision"]), self.pins["application"],
                                      digest(self.catalog.bootstrap), digest(meta["timestamp.json"]))
        evidence = app.ApplicationEvidence(owner, self.pins["companion"], digest(self.binding), **self.material,
            origin_raw=(origin / "annotated-doc.origin-review.json").read_bytes(),
            proof_raw=(origin / "annotated-doc.provenance.json").read_bytes(), decision_raw=self.draft["decision"],
            companion_policy=self.proofs["companion"]["policy"], companion_attestation=self.proofs["companion"]["attestation"])
        return dict(ledger=self.ledger, manifests={}, checkpoint_raw=self.ledger.checkpoint(),
                    request_raw=encode(self.request), submitted_proposal_raw=self.draft["proposal"],
                    review_raw=self.draft["review"], metadata_files=meta, cache_dir=self.cache,
                    bootstrap=self.catalog.bootstrap, inputs=evidence, **self.builder)

    def test_owner_review_alone_cannot_reserve(self):
        _, publisher = app.binding_paths(*KEY)
        with self.assertRaises(LedgerError) as rejected:
            app.reserve_application(**self.args(child={publisher: None}))
        self.assertIn("TARGET_MISSING", str(rejected.exception.__cause__))
        self.assertEqual(self.floor, outbox(self.ledger, {}, prior=self.floor))

    def test_modified_builder_proof_and_owner_pin(self):
        args = self.args()
        for change in (dict(companion_policy_sha256=self.pins["application"]),
                       dict(companion_attestation=args["attestation_raw"]),
                       dict(binding_sha256=digest(b"other")), dict(decision_raw=b"{}")):
            with self.subTest(change=list(change)), self.assertRaises(LedgerError) as rejected:
                app.reserve_application(**dict(args, inputs=replace(args["inputs"], **change)))
            self.assertIsInstance(rejected.exception.__cause__, ValueError)
        self.assertEqual(self.floor, outbox(self.ledger, {}, prior=self.floor))

    def readback(self, raw, version, name, prior=None):
        metadata = self.metadata(version, top={PREVIEW: raw[0], TARGET: raw[1]})
        selected = reconcile(self.ledger, self.manifests, floor=self.floor, raw=raw, prior=prior,
                             cache_dir=self.reader, metadata_base_url=BASE, fetcher=MemoryMetadata(metadata),
                             bootstrap=self.catalog.bootstrap if prior is None else None)
        if self.output:
            files = dict(catalog=raw[0], published=raw[1], timestamp=metadata["timestamp.json"],
                         snapshot=metadata[f"{version}.snapshot.json"], targets=metadata[f"{version}.targets.json"])
            if prior is None:
                files["root"] = self.catalog.bootstrap
            directory = self.output / name
            directory.mkdir(mode=0o700)
            for k, v in files.items():
                (directory / (k + ".json")).write_bytes(v)
            self.selections[name] = {k + "_sha256": digest(v) for k, v in files.items()}
        return selected

    def test_publication_restart_controls_and_manager_transfer(self):
        self.output = WORK / "test-publication" if os.environ.get("EMIT_APPLICATION_PUBLICATION") == "1" else None
        self.selections = {}
        if self.output:
            self.output.mkdir(mode=0o700)
        reserve = self.args()
        receipt = app.reserve_application(**reserve)
        self.assertEqual(receipt, app.reserve_application(**reserve))
        with self.assertRaisesRegex(LedgerError, "APPLICATION_RETRY"):
            app.reserve_application(**dict(reserve, inputs=replace(reserve["inputs"], producer=b"changed")))
        prior = outbox(self.ledger, self.manifests, prior=self.floor)
        selected = self.readback(prior, 2, "reserved")
        with self.assertRaisesRegex(AdmissionError, "PUBLICATION_REQUIRED"):
            select_published(selected, *KEY)
        common = dict(ledger=self.ledger, manifests=self.manifests, inputs=reserve["inputs"], prior=prior, **self.builder)
        rid = str(uuid4())
        policy, decision = app.prepare_application_approval(request_id=rid, **common)
        top, delegated = approval_path(rid), producer_path(*KEY)
        other = approval_bytes(selected, *KEY, str(uuid4()), digest(policy))

        def publication(version, change=None, registry=None):
            meta = self.metadata(version, top={top: decision, **(registry or {})},
                                 child={delegated: decision if change is None else change})
            return dict(**common, approval_raw=decision, release_policy_raw=policy, metadata_files=meta,
                        timestamp_sha256=digest(meta["timestamp.json"]), cache_dir=self.cache)

        valid = publication(6)
        evidence = common["inputs"]
        changed = replace(evidence, companion_attestation=common["attestation_raw"])
        # Unrelated publisher decision, missing top-level binding and a stale candidate review.
        for args in (dict(valid, inputs=changed), dict(valid, release_policy_raw=policy + b" "),
                     dict(valid, inputs=replace(evidence, proof_raw=b"{}")),
                     publication(3, other), publication(4, registry={app.binding_paths(*KEY)[0]: None}),
                     publication(5, registry={top: self.draft["decision"]})):
            with self.assertRaises(AdmissionError):
                publish(**args)
            self.assertEqual(outbox(self.ledger, self.manifests, prior=prior), prior)
        published = publish(**valid)
        self.assertEqual(publish(**valid), published)
        self.assertTrue(published["publication_committed"])
        self.assertFalse(published["installable"] or published["grants_authority"])
        current = outbox(self.ledger, self.manifests, prior=prior)
        authenticated = self.readback(current, 7, "published", prior)
        admission, result = select_published(authenticated, *KEY)
        self.assertEqual(result, published)
        self.assertEqual(admission["provenance_review_sha256"], digest(self.binding))
        self.assertEqual(result["approval"]["release_policy_sha256"], digest(policy))
        self.assertEqual(parse(policy)["binding"], parse(self.binding))
        with self.assertRaises(AdmissionError):
            publish(**dict(valid, timestamp_sha256=digest(b"other")))
        for rev, operation, name in ((1, "WITHDRAW", "withdrawn"), (2, "REVOKE", "revoked")):
            req, notice = control(self.request, operation, rev)
            writer = CandidateLedger(self.ledger.path, CAT, self.ledger.ledger_id, authorizer=fixture_policy)
            writer.apply(encode(req), self.draft["proposal"], notice)
            before = current
            current = outbox(self.ledger, self.manifests, prior=before)
            pair = self.readback(current, 7 + rev, name, before)
            with self.assertRaisesRegex(AdmissionError, "RELEASE_NOT_SELECTABLE"):
                select_published(pair, *KEY)
            reopened = CandidateLedger(self.ledger.path, CAT, self.ledger.ledger_id,
                                       minimum_checkpoint=self.ledger.checkpoint())
            self.assertEqual(publish(**dict(valid, ledger=reopened, prior=current)), published)
            self.assertEqual(reopened.current(*KEY)["state_after"], name.upper())
        if self.output:
            self.selections.update(policy_sha256=digest(policy), receipt_sha256=digest(encode(published)),
                                   decision_sha256=digest(self.draft["decision"]))
            for name, value in (("policy", policy), ("manifest", self.draft["manifest"]),
                                ("descriptor", self.draft["descriptors"]["extensions/on-demand.json"]),
                                ("decision", self.draft["decision"]), ("selections", encode(self.selections))):
                (self.output / (name + ".json")).write_bytes(value)
        print("APPLICATION_OFFLINE_PUBLICATION_PASS", KEY, "RESERVED PUBLISHED WITHDRAWN REVOKED installation HOLD")


if __name__ == "__main__":
    unittest.main(verbosity=2)
