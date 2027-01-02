"""D.4E with actual Foundation inputs and disposable roles. No producer release."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import sys
import unittest
from uuid import uuid4

from catalog_contract import AdmissionError
import cli_runtime_profile as runtime
from proposal import digest, encode_proposal as encode, parse
from published_release import TARGET, approval_bytes, select_published, validate_pair
import reservation
from reservation import BUILD, CAT, KEY, PREVIEW
import target_evidence
from test_release_ledger import control, fixture_policy
from tools.cli_publication import CliEvidence, ProfiledCliEvidence, prepare_cli_approval, producer_path
from tools.cli_reservation import reserve_cli
from tools.producer_release import prepare_policy
from tools.publication_authority import approval_path
from tools.published_catalog import outbox, publish, reconcile
from tools.release_ledger import CandidateLedger
from tools.review_trusted_candidate import BASE, MemoryMetadata


class CliApproval(reservation.ReservationCase):
    def setUp(self):
        super().setUp()
        a = self.reservation = self.args()
        reserve_cli(**a)
        self.prior = outbox(self.ledger, self.manifests, prior=self.floor)
        self.view = validate_pair(*self.prior, CAT, self.ledger.ledger_id)
        self.evidence = CliEvidence(**{k: a[k] for k in CliEvidence.__dataclass_fields__})
        self.common = dict(ledger=self.ledger, manifests=self.manifests, inputs=self.evidence, prior=self.prior,
                           policy_raw=a["policy_raw"], attestation_raw=a["attestation_raw"])
        self.rid = str(uuid4())
        self.policy, self.approval = prepare_cli_approval(request_id=self.rid, **self.common)
        self.registry = approval_path(self.rid)
        self.producer = producer_path(*KEY)
        self.cache = self.root / "reader"
        self.cache.mkdir(mode=0o700)

    def attach_profile(self, raw, pin):
        self.evidence = ProfiledCliEvidence(**vars(self.evidence), profile_raw=raw, profile_sha256=pin)
        self.common["inputs"] = self.evidence
        self.policy, self.approval = prepare_cli_approval(request_id=self.rid, **self.common)

    def metadata(self, version, *, top=None, delegated=None, mapping=True, **options):
        a = self.reservation
        targets = {BUILD: self.standard[1]["build_raw"], self.registry: self.approval, **(top or {})}
        child = {self.producer: self.approval, **(delegated or {})}
        bundle = self.catalog.bundle(
            None, version=version, cli=(a["submitted_proposal_raw"], a["review_raw"],
                                        a["binding_raw"] if mapping else None),
            extra_targets={k: v for k, v in targets.items() if v is not None},
            publisher_targets={k: v for k, v in child.items() if v is not None}, **options)
        return bundle["metadata_files"]

    def publication(self, version=2, **options):
        files = self.metadata(version, **options)
        return dict(**self.common, approval_raw=self.approval, release_policy_raw=self.policy,
                    metadata_files=files, timestamp_sha256=digest(files["timestamp.json"]),
                    cache_dir=self.reservation["cache_dir"])

    def readback(self, raw, version, *, previous=None, **options):
        top = {PREVIEW: raw[0], TARGET: raw[1]}
        if previous is None:
            top[self.registry] = None
        files = self.metadata(version, top=top, delegated={self.producer: None} if previous is None else {})
        pair = reconcile(self.ledger, self.manifests, floor=self.floor, raw=raw, prior=previous,
                         cache_dir=self.cache, metadata_base_url=BASE, fetcher=MemoryMetadata(files),
                         bootstrap=self.catalog.bootstrap if previous is None else None)
        self.manager_view(raw, files, version, **options)
        return pair

    def change(self, op, revision):
        writer = CandidateLedger(self.ledger.path, CAT, self.ledger.ledger_id, authorizer=fixture_policy)
        a = self.reservation
        request, notice = control(parse(a["request_raw"]), op, revision)
        writer.apply(encode(request), a["submitted_proposal_raw"], notice)

    def rejected(self, args):
        with self.assertRaises(AdmissionError):
            publish(**args)
        self.assertEqual(outbox(self.ledger, self.manifests, prior=self.prior), self.prior)

    def test_profile_requires_one_exact_decision_by_both_roles(self):
        old_policy, old_approval, old_inputs = self.policy, self.approval, self.evidence
        sample = Path(runtime.__file__).with_name("cli-runtime.example.json").read_bytes()
        pin = "sha256:728e6bcbb5f4490ba2d9baccf612afa09067b453ca75ff0e505f6ca4fef01d19"
        self.attach_profile(sample, pin)
        self.assertNotEqual(old_approval, self.approval)
        self.assertEqual(encode(parse(self.policy)["target_policy"]), old_policy)
        self.assertEqual(parse(self.approval)["release_policy_sha256"], digest(self.policy))
        # Two individually valid signatures over different decisions cannot be combined.
        self.rejected(self.publication(2, delegated={self.producer: old_approval}))
        self.rejected(self.publication(3, top={self.registry: old_approval}))
        args = self.publication(4)
        other = parse(sample)
        other["commands"]["demo"]["options"]["events"] += 1
        changed = encode(other)
        for replacement in (old_inputs, replace(self.evidence, profile_sha256=digest(b"other")),
                            replace(self.evidence, profile_raw=sample + b" "),
                            replace(self.evidence, profile_raw=changed, profile_sha256=digest(changed))):
            self.rejected(dict(args, inputs=replacement))
        self.rejected(dict(args, release_policy_raw=old_policy))
        receipt = publish(**args)
        current = outbox(self.ledger, self.manifests, prior=self.prior)
        self.assertEqual(publish(**dict(args, prior=current)), receipt)
        pair = self.readback(current, 5, receipt=receipt)
        admission, published = select_published(pair, *KEY)
        self.assertEqual(published, receipt)
        self.assertEqual(runtime.resolve(self.policy, published["approval"], admission,
                                         self.evidence.owner.owner_policy_sha256, self.evidence.inputs["python"],
                                         digest(self.candidate.target.evidence)), (old_policy, sample))
        self.assertFalse(published["installable"] or published["grants_authority"])
        self.assertNotIn("rgd_cognition", sys.modules)

    def test_signed_pair_restart_and_terminal_controls(self):
        ev = self.evidence
        self.assertEqual(self.policy, prepare_policy(self.view, KEY, ev.inputs["wheel"], ev.owner_policy_raw,
                                                     ev.owner.owner_policy_sha256, [self.candidate]))
        self.assertEqual(parse(self.approval)["operation"], "PUBLISH_OFFLINE")
        self.assertEqual(target_evidence.select(self.policy, parse(self.approval), ev.owner.owner_policy_sha256,
                                                ev.inputs["python"]), digest(self.candidate.target.evidence))
        self.readback(self.prior, 2)
        args = self.publication(3)
        receipt = publish(**args)
        raw = outbox(self.ledger, self.manifests, prior=self.prior)
        self.assertEqual(raw[0], self.prior[0])
        pair = self.readback(raw, 4, previous=self.prior, receipt=receipt)
        admission, published = select_published(pair, *KEY)
        self.assertEqual(published, receipt)
        self.assertTrue(published["publication_committed"])
        self.assertEqual(published["approval"], parse(self.approval))
        for row in (admission, published, pair[1]):
            self.assertFalse(row["installable"] or row["grants_authority"])
        for rev, op, state in ((1, "WITHDRAW", "WITHDRAWN"), (2, "REVOKE", "REVOKED")):
            self.change(op, rev)
            previous = raw
            raw = outbox(self.ledger, self.manifests, prior=previous)
            pair = self.readback(raw, 4 + rev, previous=previous, state=state, receipt=receipt)
            self.assertEqual(pair[1]["publications"], [receipt])
            with self.assertRaisesRegex(AdmissionError, "RELEASE_NOT_SELECTABLE"):
                select_published(pair, *KEY)
            reopened = CandidateLedger(self.ledger.path, CAT, self.ledger.ledger_id,
                                       minimum_checkpoint=self.ledger.checkpoint())
            self.assertEqual(publish(**dict(args, ledger=reopened, prior=raw)), receipt)
            self.assertEqual(reopened.current(*KEY)["state_after"], state)
        self.assertNotIn("rgd_cognition", sys.modules)

    def test_distinct_current_decisions_required(self):
        other = approval_bytes(self.view, *KEY, str(uuid4()), digest(self.policy))
        for version, changes in enumerate((
                dict(delegated={self.producer: None}), dict(top={self.registry: None}),
                dict(top={self.registry: other}), dict(delegated={self.producer: other}),
                dict(top={self.producer: self.approval}), dict(top={BUILD: None}),
                dict(top={BUILD: b"other"}), dict(mapping=False), dict(missing_review=True),
                dict(missing_proposal=True), dict(withdraw=True), dict(overlap=True),
                dict(shared_key=True), dict(bad_registry_signature=True),
                dict(bad_publisher_signature=True), dict(expired=True)), 2):
            with self.subTest(version=version, change=changes.keys()):
                self.rejected(self.publication(version, **changes))

    def test_even_both_signers_cannot_substitute_target_policy(self):
        # A schema-valid selection on a different CPython target, approved by both roles.
        changed = target_evidence.release_policy(self.evidence.owner.owner_policy_sha256,
                                                 parse(self.approval)["admission_sha256"],
                                                 {"3.12.16": digest(self.candidate.target.evidence)})
        decision = approval_bytes(self.view, *KEY, self.rid, digest(changed))
        args = self.publication(top={self.registry: decision}, delegated={self.producer: decision})
        with self.assertRaisesRegex(AdmissionError, "CLI_RELEASE_POLICY"):
            publish(**dict(args, approval_raw=decision, release_policy_raw=changed))
        self.assertEqual(outbox(self.ledger, self.manifests, prior=self.prior), self.prior)

    def test_raw_evidence_required_again_under_writer_lock(self):
        ev = self.evidence
        args = self.publication()
        for change in (dict(inputs={}), dict(approval_raw=b"{}"), dict(projection_raw=b"unexpected"),
                       dict(inputs=replace(ev, owner=replace(ev.owner, namespace="org.other"))),
                       dict(inputs=replace(ev, inputs=dict(ev.inputs, reference_wheel=b"other"))),
                       dict(inputs=replace(ev, proofs={})), dict(inputs=replace(ev, binding_raw=b"{}")),
                       dict(inputs=replace(ev, owner_policy_raw=b"{}")), dict(policy_raw=b"{}"),
                       dict(attestation_raw=b"{}"), dict(timestamp_sha256=ev.owner.timestamp_sha256)):
            with self.subTest(field=change.keys()):
                self.rejected(dict(args, **change))

    def test_preparation_does_not_authorize_or_cross_control(self):
        for change in (dict(prior=None), dict(prior=self.floor),
                       dict(request_id=parse(self.reservation["request_raw"])["request_id"])):
            with self.subTest(field=change.keys()), self.assertRaises(AdmissionError):
                prepare_cli_approval(**{**self.common, "request_id": self.rid, **change})
        self.change("WITHDRAW", 1)
        with self.assertRaises(AdmissionError):
            publish(**self.publication())
        current = outbox(self.ledger, self.manifests, prior=self.prior)
        self.assertEqual(parse(current[1])["publications"], [])
        with self.assertRaises(AdmissionError):
            prepare_cli_approval(**dict(self.common, prior=current, request_id=self.rid))

    def test_reservation_cache_and_later_snapshot_required(self):
        self.rejected(self.publication(1))
        args = self.publication()
        self.rejected(dict(args, cache_dir=self.cache))
        (args["cache_dir"] / "snapshot.json").unlink()
        self.rejected(args)

    def test_interrupted_refresh_retains_floor_and_recovers_in_place(self):
        partial = self.publication(3)
        del partial["metadata_files"]["3.snapshot.json"]
        self.rejected(partial)
        cache = partial["cache_dir"]
        self.assertEqual(parse((cache / "timestamp.json").read_bytes())["signed"]["version"], 3)
        self.assertEqual(parse((cache / "snapshot.json").read_bytes())["signed"]["version"], 1)
        self.rejected(self.publication(2))
        self.assertTrue(publish(**self.publication(4))["publication_committed"])

    def test_delegation_rotated_to_builder_and_rollback_after_rejection(self):
        old = self.publication(2)
        original = self.catalog.keys["publisher"]
        self.catalog.keys["publisher"] = self.builder
        with self.assertRaises(AdmissionError) as failure:
            publish(**self.publication(3))
        self.assertEqual(str(failure.exception.__cause__), "BUILDER_ROLE_KEY_REUSE")
        self.catalog.keys["publisher"] = original
        # The immutable ledger did not advance, but TUF saw version 3.
        self.rejected(old)
        self.assertTrue(publish(**self.publication(4))["publication_committed"])

    def test_concurrent_retry_is_historical_only(self):
        args = self.publication()
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(lambda _: publish(**args), [1, 2]))
        self.assertEqual(receipts[0], receipts[1])
        current = outbox(self.ledger, self.manifests, prior=self.prior)
        self.assertEqual(parse(current[1])["publications"], [receipts[0]])
        with self.assertRaisesRegex(AdmissionError, "PUBLICATION_RETRY_CONFLICT"):
            publish(**self.publication(3))
        with self.assertRaisesRegex(AdmissionError, "ALREADY_PUBLISHED"):
            prepare_cli_approval(**dict(self.common, prior=current, request_id=str(uuid4())))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
