"""One real C.1 wheel, test-only delegation and signing keys, disposable private ledger."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from securesystemslib.signer import CryptoSigner
from admission import project_admission
from catalog_contract import AdmissionError, select_preview, verify_preview_artifact
import cli_distribution as cli
import dependency_origin as origin
from foundation import ARGS
import producer_build as build
from proposal import digest, encode_proposal as encode, parse
from provenance_fixture import sign_statement
from published_release import TARGET, approval_bytes, select_published, validate_pair
from test_catalog_preview import TARGET as PREVIEW
import test_catalog_preview as preview_cases
from test_release_ledger import CAT, control, fixture_policy, reserve_request
from test_trusted_review import CatalogFixture, NAMESPACE
from tools import foundation_intake as intake
from tools.cli_reservation import Selection, reserve_cli, review_cli
from tools.project_catalog import project_catalog
from tools.published_catalog import initialize_publications, outbox, publish
from tools.release_ledger import CandidateLedger, LedgerError

MANAGER, CORE = [Path(p).resolve(strict=True) for p in sys.argv[6:8]]
KEY = ("org.example.cli", "0.1.0-alpha.1")
SUFFIX = "/".join(KEY)
MAPPING = cli.mapping_target(*KEY)
BUILD = "build-reviews/" + SUFFIX + ".json"


class ReservationCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        inputs, materials, candidate, pins = intake.checked_inputs(*ARGS)
        cls.materials, cls.pins, cls.candidate = materials, pins, candidate
        manifest, descriptors = cli.declare(
            module_id=KEY[0], module_version=KEY[1], display_name="Test CLI", functional_roles=["cognition"],
            extension_kind="example.cli", package_name="rgd-cognition", package_version="0.1.0a1", dependencies=[])
        proposal, binding = cli.prepare(manifest, descriptors, inputs["wheel"], materials)
        cls.base = dict(inputs=inputs, manifest_raw=manifest, descriptor_bytes=descriptors,
                        binding_raw=binding, proofs=candidate.proofs)
        cls.builder = CryptoSigner.generate_ed25519()
        cls.standard = cls.prepare(cls.builder)
        if cls.standard[1]["submitted_proposal_raw"] != proposal:
            raise RuntimeError("Proposal drift")

    @classmethod
    def prepare(cls, signer):
        policy = encode(dict(schema_version=build.POLICY, builder_id="https://example.invalid/builders/cli",
                             builder_keyid=signer.public_key.keyid, builder_public_key=signer.public_key.keyval["public"],
                             materials_sha256=digest(cls.materials), grants_authority=False))
        dsse = sign_statement(build.statement(policy, cls.materials, str(uuid4())), signer)
        signed = build.verify(**cls.base["inputs"], policy_raw=policy, policy_sha256=digest(policy),
                              attestation_raw=dsse)
        owner = origin.owner_policy(digest(encode(signed)), [(intake.EVIDENCE, intake.LOCK, cls.pins)])
        raw = dict(**cls.base, policy_raw=policy, attestation_raw=dsse, owner_policy_raw=owner)
        targets = review_cli(**raw, binding_sha256=digest(raw["binding_raw"]), namespace=NAMESPACE,
                             policy_sha256=digest(policy), owner_policy_sha256=digest(owner))
        return raw, targets

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.catalog = CatalogFixture()
        self.ledger = CandidateLedger.initialize(self.root / "ledger.sqlite", CAT, str(uuid4()))
        self.floor = initialize_publications(self.ledger, {})
        self.cp = self.ledger.checkpoint()
        self.manifests = {KEY: self.base["manifest_raw"]}

    def args(self, *, sample=None, mapping=True, build_target=True, extra=None, **options):
        inputs, targets = sample or self.standard
        cli_targets = (targets["submitted_proposal_raw"], targets["review_raw"],
                       inputs["binding_raw"] if mapping else None)
        files = {BUILD: targets["build_raw"]} if build_target else {}
        bundle = self.catalog.bundle(None, cli=cli_targets, extra_targets={**files, **(extra or {})}, **options)
        timestamp = digest(bundle["metadata_files"]["timestamp.json"])
        owner = Selection(*KEY, NAMESPACE, digest(inputs["binding_raw"]), digest(inputs["policy_raw"]),
                          digest(inputs["owner_policy_raw"]), timestamp)
        request = reserve_request(self.ledger.ledger_id, bundle["submitted_proposal_raw"], bundle["review_raw"])
        return dict(owner=owner, request_raw=encode(request), ledger=self.ledger, checkpoint_raw=self.cp,
                    manifests={}, bootstrap=self.catalog.bootstrap, cache_dir=Path(tempfile.mkdtemp(dir=self.root)),
                    **inputs, **bundle)

    def manager_view(self, raw, metadata, version, *, state="RESERVED_CANDIDATE", receipt=None):
        consumer = self.root / "consumer"
        first = not consumer.exists()
        consumer.mkdir(mode=0o700, exist_ok=True)
        folder = consumer / "bundle"
        folder.mkdir(mode=0o700)
        files = {"catalog.json": raw[0], "published.json": raw[1]}
        if first:
            files["root.json"] = self.catalog.bootstrap
        for name in ("timestamp.json", f"{version}.snapshot.json", f"{version}.targets.json"):
            files[name.removeprefix(f"{version}.")] = metadata[name]
        for name, value in files.items():
            (folder / name).write_bytes(value)
            (folder / name).chmod(0o600)
        for action in ("bootstrap" if first else "refresh", "restart"):
            if action == "restart":
                shutil.rmtree(folder)
            subprocess.run([sys.executable, "-IBO" if sys.flags.optimize else "-IB",
                            Path(__file__).with_name("cli_consumer.py").resolve(), MANAGER, CORE, action,
                            state, digest(encode(receipt)) if receipt else "-"],
                           cwd=consumer, check=True, timeout=30)


class Reservation(ReservationCase):
    def rejected(self, args):
        with self.assertRaises(LedgerError):
            reserve_cli(**args)
        self.assertEqual(self.ledger.checkpoint(), self.cp)
        self.assertEqual(outbox(self.ledger, {}, prior=self.floor), self.floor)

    def test_exact_reservation_restart_and_manager_readback(self):
        args = self.args()
        receipt = reserve_cli(**args)
        self.assertEqual(receipt["state_after"], "RESERVED_CANDIDATE")
        cp = self.ledger.checkpoint()
        reopened = CandidateLedger(self.ledger.path, CAT, self.ledger.ledger_id, minimum_checkpoint=cp)
        self.assertEqual(reopened.lookup_receipt(receipt["request_id"]), receipt)
        with patch("tools.cli_reservation._verify_targets", side_effect=AssertionError("refreshed retry")):
            self.assertEqual(reserve_cli(**dict(args, ledger=reopened)), receipt)
        raw = outbox(reopened, self.manifests, prior=self.floor)
        pair = validate_pair(*raw, CAT, reopened.ledger_id)
        admission = select_preview(pair[0], *KEY)
        self.assertTrue(verify_preview_artifact(admission, self.base["inputs"]["wheel"])["bytes_match"])
        self.assertFalse(admission["installable"] or admission["grants_authority"] or pair[1]["publications"])
        with self.assertRaisesRegex(AdmissionError, "PUBLICATION_REQUIRED"):
            select_published(pair, *KEY)
        self.assertNotIn("rgd_cognition", sys.modules)

        # Real manager processes only receive signed consumer bytes. Remove the
        # input bundle before restart. No credentials or ledger path are passed.
        metadata = self.catalog.bundle(None, version=2, cli=(args["submitted_proposal_raw"], args["review_raw"],
                                       args["binding_raw"]), extra_targets={PREVIEW: raw[0], TARGET: raw[1]})
        self.manager_view(raw, metadata["metadata_files"], 2)

    def test_signed_review_does_not_authorize_publication(self):
        args = self.args()
        reserve_cli(**args)
        raw = outbox(self.ledger, self.manifests, prior=self.floor)
        pair = validate_pair(*raw, CAT, self.ledger.ledger_id)
        policy = b"separate publish decision"
        approval = approval_bytes(pair, *KEY, str(uuid4()), digest(policy))
        with self.assertRaisesRegex(AdmissionError, "PUBLICATION_PROFILE_UNSUPPORTED"):
            publish(self.ledger, self.manifests, prior=raw, approval_raw=approval, release_policy_raw=policy,
                    policy_raw=args["policy_raw"], attestation_raw=args["attestation_raw"],
                    metadata_files=args["metadata_files"], inputs={}, timestamp_sha256=args["owner"].timestamp_sha256,
                    cache_dir=args["cache_dir"])
        self.assertEqual(outbox(self.ledger, self.manifests, prior=raw), raw)

    def test_independent_tuf_roles_and_four_required_targets(self):
        for option in (dict(missing_proposal=True), dict(mapping=False), dict(missing_review=True),
                       dict(build_target=False), dict(extra={BUILD: b"other"}), dict(wrong_report=True),
                       dict(extra={MAPPING: self.base["binding_raw"]}), dict(withdraw=True), dict(expired=True),
                       dict(bad_publisher_signature=True), dict(bad_registry_signature=True), dict(bypass=True)):
            with self.subTest(option=option.keys()):
                self.rejected(self.args(**option))

    def test_role_reuse_even_with_valid_statement(self):
        for role in ("publisher", "targets"):
            sample = self.prepare(self.catalog.keys[role])
            with self.subTest(role=role), self.assertRaisesRegex(LedgerError, "BUILDER_ROLE_KEY_REUSE"):
                reserve_cli(**self.args(sample=sample))
        self.assertEqual(self.ledger.checkpoint(), self.cp)

    def test_original_inputs_and_independent_pins_required(self):
        args = self.args()
        for field in ("binding_sha256", "owner_policy_sha256", "builder_policy_sha256", "timestamp_sha256"):
            self.rejected(dict(args, owner=replace(args["owner"], **{field: digest(b"other")})))
        for field in ("binding_raw", "policy_raw", "attestation_raw", "owner_policy_raw"):
            self.rejected(dict(args, **{field: b"{}"}))
        self.rejected(dict(args, proofs={}))
        for field in ("handoff", "producer_lock", "reference_wheel"):
            self.rejected(dict(args, inputs=dict(args["inputs"], **{field: b"other"})))

    def test_mixed_ledger_requires_latest_checkpoint_and_survives_reopen(self):
        Legacy = preview_cases.AdmissionTests
        Legacy.setUpClass()
        self.addCleanup(Legacy.doClassCleanups)
        old = Legacy()
        self.addCleanup(old.doCleanups)
        old.setUp()
        args = dict(self.args(), ledger=old.ledger, manifests=old.manifests,
                    checkpoint_raw=old.ledger.checkpoint())
        args["request_raw"] = encode(reserve_request(old.lid, args["submitted_proposal_raw"], args["review_raw"]))
        old.reserve()
        latest = old.ledger.checkpoint()
        with self.assertRaisesRegex(LedgerError, "CLI_CHECKPOINT_DRIFT"):
            reserve_cli(**args)
        self.assertEqual(latest, old.ledger.checkpoint())
        receipt = reserve_cli(**dict(args, checkpoint_raw=latest))
        self.assertEqual(receipt["event_sequence"], 2)
        reopened = CandidateLedger(old.path, CAT, old.lid, minimum_checkpoint=latest)
        preview = parse(project_catalog(reopened, {**old.manifests, **self.manifests}))
        self.assertEqual(select_preview(preview, *KEY)["reservation_event_sequence"], 2)
        self.assertEqual(select_preview(preview, *old.key)["reservation_event_sequence"], 1)

    def test_receipt_rebound_to_tampered_context_is_rejected(self):
        args = self.args()
        receipt = reserve_cli(**args)
        with self.ledger._transaction(False) as db:
            row = db.execute("SELECT authority_raw FROM release_events").fetchone()
        for field in ("mapping_sha256", "build_sha256", "namespace", "timestamp_version"):
            ctx = parse(row[0])
            ctx["tuf_review_context"][field] = "changed"
            modified = encode(ctx)
            with self.subTest(field=field), self.assertRaises(ValueError):
                project_admission(manifest_raw=args["manifest_raw"], proposal_raw=args["submitted_proposal_raw"],
                                  review_raw=args["review_raw"], authority_raw=modified,
                                  receipt_raw=encode(dict(receipt, authority_context_sha256=digest(modified))))

    def test_serialized_retry_and_tombstones(self):
        args = self.args()
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(lambda _: reserve_cli(**args), [1, 2]))
        self.assertEqual(receipts[0], receipts[1])
        self.assertEqual(parse(self.ledger.checkpoint())["event_sequence"], 1)
        for change in (dict(proofs={}), dict(binding_raw=b"changed"), dict(attestation_raw=b"{}"),
                       dict(inputs=dict(args["inputs"], handoff=b"other"))):
            with self.assertRaisesRegex(LedgerError, "CLI_RETRY_MISMATCH"):
                reserve_cli(**dict(args, **change))
        writer = CandidateLedger(self.ledger.path, CAT, self.ledger.ledger_id, authorizer=fixture_policy)
        for revision, op, state in ((1, "WITHDRAW", "WITHDRAWN"), (2, "REVOKE", "REVOKED")):
            request, notice = control(parse(args["request_raw"]), op, revision)
            writer.apply(encode(request), args["submitted_proposal_raw"], notice)
            self.assertEqual(reserve_cli(**args), receipts[0])
            self.assertEqual(writer.current(*KEY)["state_after"], state)
            with self.assertRaisesRegex(LedgerError, "RELEASE_ALREADY_RESERVED"):
                reserve_cli(**self.args())
            preview = parse(project_catalog(self.ledger, self.manifests))
            self.assertEqual(preview["entries"][0]["state"], state)
            with self.assertRaisesRegex(AdmissionError, "RELEASE_NOT_SELECTABLE"):
                select_preview(preview, *KEY)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
