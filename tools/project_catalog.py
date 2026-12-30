"""Owner-only candidate catalog projection from a trusted private ledger.

No signing, publication, install, or second registry. Use only the explicitly
provisioned ledger with approved provenance authorizer and independent reviewer.
"""
from proposal import digest,encode_proposal
from admission import project_admission
from catalog_contract import AdmissionError,validate_catalog
from tools.release_ledger import scope_checkpoint

def project_catalog(ledger,manifests):
    """Project all entries (including tombstones) from ONE audited read snapshot.

    Manifests keyed by exact (module_id,module_version). Original reservation
    evidence is immutable; latest control receipt determines preview state.
    Any unsupported historical reservation fails the entire preview.
    """
    with ledger._transaction(False) as db:
        return project_snapshot(ledger, db, manifests)


def project_snapshot(ledger, db, manifests):
    """Reuse the audited projection inside an existing ledger transaction."""
    if type(manifests) is not dict or len(manifests)>16:
        raise AdmissionError("CATALOG_INPUT_LIMIT")
    states,seq,head=ledger._audit(db)
    if len(states)>16 or set(states)!=set(manifests):
        raise AdmissionError("CATALOG_MANIFEST_SET_MISMATCH")
    entries=[]
    for key in sorted(states):
        first=db.execute("SELECT * FROM release_events WHERE module_id=? AND module_version=? AND revision=1",
                         key).fetchone()
        current=states[key]
        if first is None:
            raise AdmissionError("RESERVATION_MISSING")
        a=project_admission(manifest_raw=manifests[key],proposal_raw=first["proposal_raw"],
            review_raw=first["evidence_raw"],receipt_raw=first["receipt_raw"],
            authority_raw=first["authority_raw"])
        entries.append({"admission":a,"state":current["state_after"],
            "release_revision":current["release_revision"],"state_event_sequence":current["event_sequence"],
            "state_receipt_sha256":digest(encode_proposal(current))})
    c={"schema_version":"openrgd.catalog-preview.v0.1-candidate",
       "catalog_id":ledger.catalog_id,"ledger_id":ledger.ledger_id,
       "checkpoint":scope_checkpoint(ledger.catalog_id,ledger.ledger_id,ledger.legacy_raw,seq,head),
       "entries":entries,"publication_committed":False,"installable":False,"grants_authority":False}
    raw=encode_proposal(c)
    validate_catalog(raw,ledger.catalog_id,ledger.ledger_id)
    return raw
