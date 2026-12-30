"""Disposable TUF, Git, real wheel and SQLite. No production trust or provider execution."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
import os
import shutil
import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4

import test_catalog_preview as preview
from test_release_ledger import CAT
from catalog_contract import AdmissionError
from proposal import digest, encode_proposal as encode, parse
from published_release import TARGET, approval_bytes, select_published, validate_pair
from rgd_registry import core as legacy
from tools.publication_authority import approval_path
from tools.published_catalog import initialize_publications, outbox, publish, reconcile
from tools.published_reader import read_authenticated_pair
from tools.release_ledger import CandidateLedger
from tools.review_trusted_candidate import BASE, MemoryMetadata

POLICY = b"Registry offline wheel test policy v1"


def prepare(ledger, manifests, floor, release_key, inputs, signed, cache, catalog, *,
            extra=None, projection_raw=None, version=2, release_policy_raw=POLICY, **options):
    pair = validate_pair(*floor, CAT, ledger.ledger_id)
    rid = str(uuid4())
    raw = approval_bytes(pair, *release_key, rid, digest(release_policy_raw))
    targets = {**(extra or {}), approval_path(rid): raw}
    files = catalog.bundle(inputs, version, extra_targets=targets, **options)["metadata_files"]
    return dict(ledger=ledger, manifests=manifests, prior=floor, approval_raw=raw,
                release_policy_raw=release_policy_raw, inputs=inputs, policy_raw=signed["policy_raw"],
                attestation_raw=signed["attestation_raw"], projection_raw=projection_raw,
                metadata_files=files, timestamp_sha256=digest(files["timestamp.json"]), cache_dir=cache)


def signed_view(catalog, inputs, raw, cache, version=3, prior=None, **options):
    targets = {preview.TARGET: raw[0], TARGET: raw[1]}
    files = catalog.bundle(inputs, version, extra_targets=targets, **options)["metadata_files"]
    return dict(raw=raw, cache_dir=cache, metadata_base_url=BASE, fetcher=MemoryMetadata(files),
                bootstrap=catalog.bootstrap if prior is None else None, prior=prior)


class PublicationTests(unittest.TestCase):
    # Reuse the same built fixture, authorizer, reservation and control path.
    @classmethod
    def setUpClass(cls):
        preview.AdmissionTests.setUpClass()
        cls.addClassCleanup(preview.AdmissionTests.doClassCleanups)

    def setUp(self):
        x = self.x = preview.AdmissionTests()
        self.addCleanup(x.doCleanups)
        x.setUp()
        x.reserve()
        self.floor = initialize_publications(x.ledger, x.manifests)
        self.args = self.approval()

    def approval(self, **options):
        x = self.x
        return prepare(x.ledger, x.manifests, self.floor, x.key, x.inputs, x.prov,
                       x.writer_cache, x.catalog, **options)

    def read(self, prior=None):
        return outbox(self.x.ledger, self.x.manifests, prior=self.floor if prior is None else prior)

    def reconcile(self, raw, version=3, prior=None, **options):
        x = self.x
        view = signed_view(x.catalog, x.inputs, raw, x.reader_cache, version, prior, **options)
        return reconcile(x.ledger, x.manifests, floor=self.floor, **view)

    def test_private_commit_signed_pair_and_unchanged_preview(self):
        x = self.x
        before = (legacy.REGISTRY_ROOT / "index.json").read_bytes()
        with self.assertRaisesRegex(AdmissionError, "PUBLICATION_REQUIRED"):
            select_published(validate_pair(*self.floor, CAT, x.lid), *x.key)
        with patch.object(legacy, "install", side_effect=AssertionError("install")):
            receipt = publish(**self.args)
            actual = self.read()
            self.assertEqual(self.floor[0], actual[0])
            self.assertEqual(x.view(), actual[0])
            self.assertEqual(x.ledger.current(*x.key)["state_after"], "RESERVED_CANDIDATE")
            view = self.reconcile(actual)
            admission, published = select_published(view, *x.key)
            self.assertEqual(published, receipt)
            self.assertIs(receipt["publication_committed"], True)
            self.assertIs(admission["publication_committed"], False)
            for record in (receipt, admission, view[1]):
                self.assertIs(record["installable"], False)
                self.assertIs(record["grants_authority"], False)
        self.assertEqual(before, (legacy.REGISTRY_ROOT / "index.json").read_bytes())

    def test_review_alone_and_wrong_approval_bytes(self):
        x = self.x
        path = approval_path(parse(self.args["approval_raw"])["request_id"])
        for i, targets in enumerate(({}, {path: self.args["approval_raw"] + b"\n"}), 2):
            files = x.catalog.bundle(x.inputs, i, extra_targets=targets)["metadata_files"]
            with self.assertRaises(AdmissionError):
                publish(**dict(self.args, metadata_files=files, timestamp_sha256=digest(files["timestamp.json"])))
            self.assertEqual(self.read(), self.floor)
        publish(**self.approval(version=4))

    def test_invalid_authority_and_expiry(self):
        for option in ("bad_registry_signature", "bad_publisher_signature", "expired",
                       "shared_key", "withdraw", "missing_review"):
            with self.subTest(option=option), self.assertRaises(AdmissionError):
                publish(**self.approval(**{option: True}))
            self.assertEqual(self.read(), self.floor)

    def test_owner_policy_and_proof_substitution(self):
        wrong = deepcopy(self.x.inputs)
        wrong["artifact_bytes"]["wheel"] += b"x"
        for fields in (dict(inputs=wrong), dict(release_policy_raw=POLICY + b"2"),
                       dict(timestamp_sha256=digest(b"another timestamp")),
                       dict(policy_raw=self.args["policy_raw"] + b" "),
                       dict(attestation_raw=self.args["attestation_raw"] + b" "),
                       dict(cache_dir=self.x.reader_cache), dict(prior=None)):
            with self.assertRaises(AdmissionError):
                publish(**dict(self.args, **fields))
        self.assertEqual(self.read(), self.floor)

    def test_mismatched_checkpoint_and_reservation_id(self):
        a = parse(self.args["approval_raw"])
        for fields in (dict(checkpoint=dict(a["checkpoint"], event_sha256=digest(b"other"))),
                       dict(admission_sha256=digest(b"other")), dict(request_id=self.x.request["request_id"]),
                       dict(previous_publication_sha256=digest(b"another publication"))):
            with self.assertRaises(AdmissionError):
                publish(**dict(self.args, approval_raw=encode(dict(a, **fields))))
        self.assertEqual(self.read(), self.floor)

    def test_withdraw_before_commit(self):
        self.x.dispose("WITHDRAW", 1)
        with self.assertRaisesRegex(AdmissionError, "RELEASE_NOT_SELECTABLE"):
            publish(**self.args)
        self.assertFalse(parse(self.read()[1])["publications"])

    def test_tombstones_survive_restart_and_retry(self):
        x = self.x
        receipt = publish(**self.args)
        prior = self.read()
        self.reconcile(prior)
        for rev, op, state in ((1, "WITHDRAW", "WITHDRAWN"), (2, "REVOKE", "REVOKED")):
            x.dispose(op, rev)
            x.ledger = CandidateLedger(x.path, CAT, x.lid)
            current = self.read(prior)
            pair = self.reconcile(current, 3 + rev, prior=prior)
            self.assertEqual(pair[0]["entries"][0]["state"], state)
            self.assertEqual(publish(**dict(self.args, ledger=x.ledger, prior=current)), receipt)
            self.assertEqual(self.read(current), current)
            with self.assertRaises(AdmissionError):
                select_published(pair, *x.key)
            prior = current
        with self.assertRaises(AdmissionError):
            self.reconcile(self.floor, 6, prior=prior)

    def test_signed_stale_view_and_signed_receipt_loss(self):
        publish(**self.args)
        stale = self.read()
        self.x.dispose("REVOKE", 1)
        with self.assertRaisesRegex(AdmissionError, "SIGNED_OUTBOX_DRIFT"):
            self.reconcile(stale)
        # Another independently provisioned consumer already retained the receipt.
        x = self.x
        private = x.root / "other"
        private.mkdir()
        for version, raw, old in ((3, stale, None), (4, self.floor, stale)):
            view = signed_view(x.catalog, x.inputs, raw, private, version, old)
            if old is None:
                read_authenticated_pair(catalog_id=CAT, ledger_id=x.lid, **view)
            else:
                with self.assertRaisesRegex(AdmissionError, "PUBLICATION_PREFIX_CHANGED"):
                    read_authenticated_pair(catalog_id=CAT, ledger_id=x.lid, **view)

    def test_unsigned_sidecar_or_mixed_view_fails(self):
        x = self.x
        publish(**self.args)
        raw = self.read()
        for i, kind in enumerate(("absent", "altered", "mixed", "expired", "bad_registry_signature"), 3):
            cache = x.root / kind
            cache.mkdir()
            opts = {kind: True} if kind in ("expired", "bad_registry_signature") else {}
            if kind == "mixed":
                x.dispose("REVOKE", 1)
                raw = self.read()[0], raw[1]
            view = signed_view(x.catalog, x.inputs, raw, cache, i, **opts)
            if kind == "absent":
                view["fetcher"] = MemoryMetadata(preview.preview_metadata(x.catalog, raw[0], i))
            if kind == "altered":
                view["raw"] = self.floor
            with self.subTest(kind=kind), self.assertRaises(AdmissionError):
                read_authenticated_pair(catalog_id=CAT, ledger_id=x.lid, **view)

    def test_serialized_writers_and_retry_conflict(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(lambda _: publish(**self.args), range(2)))
        self.assertEqual(receipts[0], receipts[1])
        self.assertEqual(len(parse(self.read()[1])["publications"]), 1)
        with self.assertRaisesRegex(AdmissionError, "RETRY_CONFLICT"):
            publish(**dict(self.args, timestamp_sha256=digest(b"changed")))
        with self.assertRaisesRegex(AdmissionError, "ALREADY_PUBLISHED"):
            publish(**self.approval(version=3))

    def test_real_process_exit_before_commit_and_after_commit(self):
        x = self.x
        for exit_code in (73, 74):
            pid = os.fork()
            if pid == 0:
                try:
                    original = x.ledger._transaction

                    @contextmanager
                    def crash(write):
                        with original(write) as db:
                            yield db
                            if write and exit_code == 73:
                                os._exit(73)
                        if write:
                            os._exit(74)

                    x.ledger._transaction = crash
                    publish(**self.args)
                finally:
                    os._exit(90)
            self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), exit_code)
            x.ledger = CandidateLedger(x.path, CAT, x.lid)
            self.args["ledger"] = x.ledger
            rows = parse(self.read()[1])["publications"]
            self.assertEqual(len(rows), exit_code - 73)
        self.assertEqual(publish(**self.args), rows[0])

    def test_restore_cannot_drop_publication_or_reinitialize(self):
        x = self.x
        copy = x.root / "earlier"
        shutil.copyfile(x.path, copy)
        publish(**self.args)
        floor = self.read()
        with self.assertRaises(AdmissionError):
            initialize_publications(x.ledger, x.manifests)
        shutil.copyfile(copy, x.path)
        with self.assertRaisesRegex(AdmissionError, "PUBLICATION_PREFIX_CHANGED"):
            self.read(floor)

    def test_missing_trigger_or_damaged_history(self):
        x = self.x
        publish(**self.args)
        with x.ledger._transaction(True) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM published_releases")
            trigger = db.execute("SELECT sql FROM sqlite_master WHERE name='publication_no_update'").fetchone()[0]
            db.execute("DROP TRIGGER publication_no_update")
            db.execute("UPDATE published_releases SET targets_raw=x'42'")
        with self.assertRaisesRegex(AdmissionError, "PUBLICATION_SCHEMA_REQUIRED"):
            self.read()
        with x.ledger._transaction(True) as db:
            db.execute(trigger)
        with self.assertRaisesRegex(AdmissionError, "PUBLICATION_HISTORY"):
            self.read()
