"""Private offline publication in CandidateLedger. No signing or distribution."""
from copy import deepcopy

from catalog_contract import key, need, select_preview
from proposal import digest, encode_proposal as encode
from published_release import (approval_bytes, catalog_bytes, check_pair_successor, decode,
                               receipt_bytes, validate_pair)
from tools.project_catalog import project_snapshot
from tools.publication_authority import verify_approval

# Add immutable receipt rows to the same database. All reservation and
# disposition transitions continue through CandidateLedger.apply. The outbox
# is the deterministic join of both histories, never a mutable "active" bit.
APP_ID = 0x52474432
DDL = (
    """CREATE TABLE published_releases (
        position INTEGER PRIMARY KEY CHECK(position BETWEEN 1 AND 16),
        reservation_seq INTEGER NOT NULL UNIQUE REFERENCES release_events(seq),
        request_id TEXT NOT NULL UNIQUE,
        timestamp_raw BLOB NOT NULL, targets_raw BLOB NOT NULL,
        receipt_raw BLOB NOT NULL, receipt_sha256 TEXT NOT NULL)""",
    """CREATE TRIGGER publication_no_update BEFORE UPDATE ON published_releases
       BEGIN SELECT RAISE(ABORT,'immutable publication'); END""",
    """CREATE TRIGGER publication_no_delete BEFORE DELETE ON published_releases
       BEGIN SELECT RAISE(ABORT,'immutable publication'); END""",
    """CREATE TRIGGER publication_ids BEFORE INSERT ON release_events
       WHEN EXISTS(SELECT 1 FROM published_releases WHERE request_id=NEW.request_id)
       BEGIN SELECT RAISE(ABORT,'publication request id'); END""",
    """CREATE TRIGGER publication_capacity BEFORE INSERT ON release_events
       WHEN NEW.revision=1 AND (SELECT count(*) FROM release_events WHERE revision=1)>=16
       BEGIN SELECT RAISE(ABORT,'catalog full'); END""",
)


def _validate(ledger, raw):
    need(type(raw) is tuple and len(raw) == 2, "RETAINED_PAIR_REQUIRED")
    return validate_pair(*raw, ledger.catalog_id, ledger.ledger_id)


def _snapshot(ledger, db, manifests, prior):
    preview = project_snapshot(ledger, db, manifests)
    schema = {r[0] for r in db.execute("SELECT sql FROM sqlite_master WHERE tbl_name IN "
                                      "('published_releases','release_events')")}
    need(db.execute("PRAGMA application_id").fetchone()[0] == APP_ID and set(DDL) <= schema,
         "PUBLICATION_SCHEMA_REQUIRED")
    sequence = db.execute("SELECT count(*) FROM release_events").fetchone()[0]
    rows = []
    for row in db.execute("SELECT * FROM published_releases ORDER BY position LIMIT 17"):
        receipt = decode("PublishedRelease", row["receipt_raw"])
        approval = receipt["approval"]
        cp = approval["checkpoint"]
        ledger._verify_checkpoint(db, encode(cp), sequence)
        first = db.execute("SELECT module_id,module_version FROM release_events WHERE seq=? AND revision=1",
                           (row["reservation_seq"],)).fetchone()
        need(row["position"] == len(rows) + 1 and first is not None and tuple(first) == key(approval)
             and row["request_id"] == approval["request_id"]
             and not db.execute("SELECT 1 FROM release_events WHERE request_id=?", (row["request_id"],)).fetchone()
             and digest(row["receipt_raw"]) == row["receipt_sha256"]
             and receipt_bytes(encode(approval), row["timestamp_raw"], row["targets_raw"]) == row["receipt_raw"],
             "PUBLICATION_HISTORY")
        rows.append(receipt)
    raw = preview, catalog_bytes(preview, rows)
    pair = _validate(ledger, raw)
    if prior is not None:
        previous = _validate(ledger, prior)
        ledger._verify_checkpoint(db, encode(previous[0]["checkpoint"]), pair[0]["checkpoint"]["event_sequence"])
        check_pair_successor(previous, pair)
    return raw, pair


def initialize_publications(ledger, manifests):
    """Explicit one-time extension only. Retain the returned pair outside SQLite."""
    with ledger._transaction(True) as db:
        need(db.execute("PRAGMA application_id").fetchone()[0] == 0, "PUBLICATION_ALREADY_INITIALIZED")
        for sql in DDL:
            db.execute(sql)
        db.execute(f"PRAGMA application_id={APP_ID}")
        return _snapshot(ledger, db, manifests, None)[0]


def outbox(ledger, manifests, *, prior):
    """Exact unsigned targets as of one audited transaction, including all controls."""
    need(prior is not None, "RETAINED_PAIR_REQUIRED")
    with ledger._transaction(False) as db:
        return _snapshot(ledger, db, manifests, prior)[0]


def publish(ledger, manifests, *, prior, approval_raw, release_policy_raw, timestamp_sha256,
            inputs, policy_raw, attestation_raw, metadata_files, cache_dir, projection_raw=None):
    """Commit a new decision or return a historical receipt for the same approved operation.

    Trusted owner supplies the current release and builder policies, timestamp pin,
    private ledger, retained pair and protected review cache. Never expose these
    parameters as producer choices. A retry conveys no current selection.
    """
    need(prior is not None, "RETAINED_PAIR_REQUIRED")
    approval = decode("PublicationApproval", approval_raw)
    rid = approval["request_id"]
    need(type(release_policy_raw) is bytes and 0 < len(release_policy_raw) <= 65536
         and digest(release_policy_raw) == approval["release_policy_sha256"], "PUBLICATION_POLICY")
    manifests = deepcopy(manifests)
    with ledger._transaction(True) as db:
        _, pair = _snapshot(ledger, db, manifests, prior)
        for receipt in pair[1]["publications"]:
            if receipt["approval"]["request_id"] == rid:
                need(receipt["approval"] == approval and receipt["approval_timestamp_sha256"] == timestamp_sha256,
                     "PUBLICATION_RETRY_CONFLICT")
                return receipt
        need(not db.execute("SELECT 1 FROM release_events WHERE request_id=?", (rid,)).fetchone(),
             "PUBLICATION_REQUEST_CONFLICT")
        expected = approval_bytes(pair, *key(approval), rid, digest(release_policy_raw))
        need(expected == approval_raw, "STALE_PUBLICATION_APPROVAL")
        admission = select_preview(pair[0], *key(approval))
        seq = admission["reservation_event_sequence"]
        first = db.execute("SELECT * FROM release_events WHERE seq=?", (seq,)).fetchone()
        stamp, targets = verify_approval(
            first, admission, approval_raw, release_policy_raw=release_policy_raw,
            inputs=deepcopy(inputs), policy_raw=policy_raw,
            attestation_raw=attestation_raw, projection_raw=projection_raw,
            metadata_files=deepcopy(metadata_files), timestamp_sha256=timestamp_sha256, cache_dir=cache_dir)
        raw = receipt_bytes(approval_raw, stamp, targets)
        db.execute("INSERT INTO published_releases VALUES (?,?,?,?,?,?,?)",
                   (len(pair[1]["publications"]) + 1, seq, rid, stamp, targets, raw, digest(raw)))
        # Validate the resulting outbox before SQLite can commit. Failure
        # rolls back the admission too. The trust cache may have advanced.
        _, after = _snapshot(ledger, db, manifests, prior)
        return after[1]["publications"][-1]


def reconcile(ledger, manifests, *, floor, raw, prior, cache_dir, metadata_base_url, fetcher, bootstrap):
    """Check signed output against the current owner outbox. No upload or activation."""
    from tools.published_reader import read_authenticated_pair

    pair = read_authenticated_pair(
        raw=raw, catalog_id=ledger.catalog_id, ledger_id=ledger.ledger_id, cache_dir=cache_dir,
        metadata_base_url=metadata_base_url, fetcher=fetcher, bootstrap=bootstrap, prior=prior)
    need(raw == outbox(ledger, manifests, prior=floor), "SIGNED_OUTBOX_DRIFT")
    return pair
