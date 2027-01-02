"""Application adapter for CandidateLedger and published_catalog.publish.

Private single-writer inputs. The reviewer supplies the pins and trusted Git
stores. No signing, installer, second ledger, or production namespace grant.
"""
from copy import deepcopy
from dataclasses import dataclass, replace
from pathlib import Path

from tuf.api.exceptions import RepositoryError
from tuf.api.metadata import Targets
from admission import project_admission
import application_release as release
from catalog_contract import key, need, select_preview
from ledger_contract import checked, decode, make_receipt
from proposal import digest, encode_proposal as encode, parse
from published_release import approval_bytes
from tools import application_intake as intake, application_owner_approval as owner_review
from tools import application_provenance_review as provenance_review
from tools.project_catalog import project_catalog
from tools.publication_authority import producer_path, verify_cache_floor
from tools.release_ledger import CandidateLedger, LedgerError, require
from tools.review_trusted_candidate import cached_metadata, verify_target_bytes


@dataclass(frozen=True)
class ApplicationEvidence:
    """Supply the owner selection and companion and binding pins out of band."""
    owner: owner_review.OwnerSelection
    companion_policy_sha256: str
    binding_sha256: str
    source_inputs: dict
    manifest_raw: bytes
    descriptor_bytes: dict
    producer: bytes
    origin_raw: bytes
    proof_raw: bytes
    decision_raw: bytes
    companion_policy: bytes
    companion_attestation: bytes


def binding_paths(module_id, version):
    return (f"application-bindings/{module_id}/{version}.json",
            f"proposals/{module_id}/application-binding-{version}.json")


def _proofs(inputs, policy_raw, attestation_raw):
    return dict(policy_pins=dict(application=inputs.owner.builder_policy_sha256,
                                 companion=inputs.companion_policy_sha256),
                proofs=dict(application=dict(policy=policy_raw, attestation=attestation_raw),
                            companion=dict(policy=inputs.companion_policy, attestation=inputs.companion_attestation)))


def prepare_binding(*, source_inputs, manifest_raw, descriptor_bytes, namespace, decision_sha256,
                    producer, policy_pins, proofs):
    """Unsigned material for the two direct binding targets. No admission here."""
    original = source_inputs["intake_inputs"]
    return release.binding(namespace=namespace, decision_sha256=decision_sha256,
                           resolution_sha256=provenance_review.RESOLUTION, manifest_raw=manifest_raw,
                           descriptor_bytes=descriptor_bytes, producer=producer,
                           selection_raw=original["selection_raw"], selection_sha256=intake.SELECTION,
                           materials=source_inputs["materials"], materials_sha256=intake.MATERIALS,
                           lock=original["lock"], wheels=original["wheels"], policy_pins=policy_pins, proofs=proofs)


def _binding(inputs, policy_raw, attestation_raw):
    need(type(inputs) is ApplicationEvidence and type(inputs.owner) is owner_review.OwnerSelection,
         "APPLICATION_EVIDENCE_REQUIRED")
    owner = inputs.owner
    raw = prepare_binding(source_inputs=inputs.source_inputs, manifest_raw=inputs.manifest_raw,
                          descriptor_bytes=inputs.descriptor_bytes, namespace=owner.namespace,
                          decision_sha256=owner.decision_sha256, producer=inputs.producer,
                          **_proofs(inputs, policy_raw, attestation_raw))
    need(digest(raw) == inputs.binding_sha256 and digest(inputs.decision_raw) == owner.decision_sha256
         and key(parse(raw)) == (owner.module_id, owner_review.VERSION), "APPLICATION_BINDING_PIN")
    return raw


def _direct_pair(cache, namespace, paths, raw):
    role = "publisher-" + namespace
    top = cached_metadata(cache, "targets", Targets).signed
    child = cached_metadata(cache, role, Targets).signed
    registry, publisher = paths
    need(publisher not in top.targets and registry not in child.targets
         and [name for name, delegation in top.delegations.roles.items()
              if delegation.is_delegated_path(publisher)] == [role], "APPLICATION_BINDING_DELEGATION")
    verify_target_bytes(top.targets.get(registry), raw)
    verify_target_bytes(child.targets.get(publisher), raw)


def _authenticate(inputs, policy_raw, attestation_raw, binding, proposal, review, metadata, cache, bootstrap, stamp):
    """Replay the actual 4L evidence and #22 decisions in this refreshed view."""
    owner = replace(inputs.owner, timestamp_sha256=stamp)
    report = parse(provenance_review.review(
        source_inputs=inputs.source_inputs, origin_raw=inputs.origin_raw, proof_raw=inputs.proof_raw,
        cache=cache, owner=owner, owner_inputs=dict(decision_raw=inputs.decision_raw,
            metadata_files=metadata, bootstrap=bootstrap), **_proofs(inputs, policy_raw, attestation_raw)))
    verified = report["candidate_owner_review"]
    doc = parse(binding)
    need(report["both_signatures_verified"] is True and report["role_key_separation_checked"] is True
         and report["provenance_sha256"] == doc["paired_review_sha256"]
         and report["resolution_sha256"] == doc["resolution_sha256"]
         and verified["proposal_sha256"] == doc["proposal_sha256"] == digest(proposal)
         and verified["review_sha256"] == digest(review)
         and verified["decision_sha256"] == doc["inspection_sha256"]
         and verified["publisher_decision_verified"] is True and verified["registry_decision_verified"] is True,
         "APPLICATION_OWNER_DRIFT")
    _direct_pair(cache, owner.namespace, binding_paths(*key(doc)), binding)
    return verified


def _fingerprint(inputs, policy, attestation, metadata, bootstrap, checkpoint, manifests):
    """Commit exact inputs for historical retries. Filesystem locations carry no authority."""
    def commit(value):
        if type(value) is bytes:
            return digest(value)
        if isinstance(value, Path):
            return None
        if type(value) is dict:
            return {k: commit(v) for k, v in value.items()}
        need(type(value) is str or value is None, "APPLICATION_INPUT_TYPE")
        return value

    values = dict(vars(inputs), owner=vars(inputs.owner))
    return digest(encode(dict(inputs=commit(values), policy=digest(policy), attestation=digest(attestation),
                              metadata=commit(metadata), bootstrap=commit(bootstrap), checkpoint=digest(checkpoint),
                              manifests=[[list(k), digest(v)] for k, v in sorted(manifests.items())])))


def reserve_application(*, ledger, checkpoint_raw, manifests, request_raw, submitted_proposal_raw, review_raw,
                        metadata_files, cache_dir, bootstrap, inputs, policy_raw, attestation_raw):
    """Require the two additional commitments before the single ledger insert."""
    try:
        req = decode("ReleaseLedgerRequest", request_raw)
        cp = decode("ReleaseLedgerCheckpoint", checkpoint_raw)
        inputs, metadata, prior = deepcopy((inputs, metadata_files, manifests))
        need(type(inputs) is ApplicationEvidence and type(inputs.owner) is owner_review.OwnerSelection,
             "APPLICATION_EVIDENCE_REQUIRED")
        owner = inputs.owner
        need(req["operation"] == "RESERVE_CANDIDATE" and key(req) == (owner.module_id, owner_review.VERSION),
             "APPLICATION_RESERVATION_SCOPE")
        fingerprint = _fingerprint(inputs, policy_raw, attestation_raw, metadata, bootstrap, checkpoint_raw, prior)
        fresh = False

        def authorize(request, proposal, evidence, previous):
            nonlocal fresh
            before = parse(project_catalog(ledger, prior))
            need(previous is None and encode(before["checkpoint"]) == checkpoint_raw
                 and len(before["entries"]) < 16, "APPLICATION_RESERVATION_VIEW")
            raw = _binding(inputs, policy_raw, attestation_raw)
            verified = _authenticate(inputs, policy_raw, attestation_raw, raw, proposal, evidence, metadata,
                                     Path(cache_dir), bootstrap, owner.timestamp_sha256)
            context = release.context(binding_raw=raw, request_sha256=digest(request), review_sha256=digest(evidence),
                                      inputs_sha256=fingerprint, trusted_root_sha256=owner.root_sha256,
                                      timestamp_sha256=owner.timestamp_sha256,
                                      snapshot_version=verified["snapshot_version"],
                                      timestamp_version=verified["timestamp_version"])
            receipt = make_receipt(req, request, context, cp["event_sequence"] + 1, cp["event_sha256"], None)
            admission = project_admission(manifest_raw=inputs.manifest_raw, proposal_raw=proposal, review_raw=evidence,
                                          receipt_raw=encode(receipt), authority_raw=context)
            need(len(encode(before)) + len(encode(admission)) + 512 <= 65536, "APPLICATION_CATALOG_LIMIT")
            fresh = True
            return context

        writer = CandidateLedger(ledger.path, ledger.catalog_id, ledger.ledger_id,
                                 authorizer=authorize, minimum_checkpoint=checkpoint_raw)
        receipt = writer.apply(request_raw, submitted_proposal_raw, review_raw)
        if not fresh:
            with ledger._transaction(False) as db:
                ledger._audit(db)
                row = db.execute("SELECT authority_raw FROM release_events WHERE request_id=?",
                                 (req["request_id"],)).fetchone()
                require(row is not None and digest(row[0]) == receipt["authority_context_sha256"]
                        and parse(row[0])["profile"] == release.CONTEXT
                        and parse(row[0])["tuf_review_context"]["inputs_sha256"] == fingerprint, "APPLICATION_RETRY")
        return receipt
    except LedgerError:
        raise
    except (RepositoryError, ValueError, KeyError, TypeError, AttributeError, IndexError, OSError) as exc:
        raise LedgerError("APPLICATION_RESERVATION_REJECTED") from exc


def _reserved(first, admission, inputs, policy_raw, attestation_raw):
    binding = _binding(inputs, policy_raw, attestation_raw)
    ctx = parse(first["authority_raw"])
    view = ctx["tuf_review_context"]
    owner = inputs.owner
    need(ctx["profile"] == release.CONTEXT and binding == encode(ctx["provenance_review"])
         and view["trusted_root_sha256"] == owner.root_sha256 and view["timestamp_sha256"] == owner.timestamp_sha256
         and digest(first["authority_raw"]) == admission["authority_context_sha256"], "APPLICATION_RESERVATION_DRIFT")
    return binding, view


def prepare_application_approval(ledger, manifests, *, prior, request_id, inputs, policy_raw, attestation_raw):
    """Rebuild the unsigned policy and decision against the retained audited pair."""
    from tools.published_catalog import _snapshot

    checked("Uuid", request_id)
    need(type(inputs) is ApplicationEvidence and type(inputs.owner) is owner_review.OwnerSelection,
         "APPLICATION_EVIDENCE_REQUIRED")
    owner = inputs.owner
    with ledger._transaction(False) as db:
        raw, pair = _snapshot(ledger, db, manifests, prior)
        need(raw == prior, "STALE_APPLICATION_APPROVAL_VIEW")
        admission = select_preview(pair[0], owner.module_id, owner_review.VERSION)
        need(not db.execute("SELECT 1 FROM release_events WHERE request_id=?", (request_id,)).fetchone(),
             "PUBLICATION_REQUEST_CONFLICT")
        first = db.execute("SELECT * FROM release_events WHERE seq=?",
                           (admission["reservation_event_sequence"],)).fetchone()
        binding, _ = _reserved(first, admission, inputs, policy_raw, attestation_raw)
        draft = owner_review.prepare(module_id=owner.module_id, namespace=owner.namespace,
                                     source_inputs=inputs.source_inputs, policy_raw=policy_raw,
                                     policy_sha256=owner.builder_policy_sha256, attestation_raw=attestation_raw)
        need(draft["decision"] == inputs.decision_raw and draft["proposal"] == first["proposal_raw"]
             and draft["review"] == first["evidence_raw"], "APPLICATION_DECISION_DRIFT")
        provenance_review._publisher(inputs.source_inputs["intake_inputs"]["wheels"], inputs.proof_raw, inputs.origin_raw)
        policy = release.release_policy(admission, binding)
        return policy, approval_bytes(pair, *key(admission), request_id, digest(policy))


def verify_application_approval(first, admission, approval_raw, release_policy_raw, *, inputs, policy_raw,
                                attestation_raw, metadata_files, cache):
    """Run only under the existing publish transaction. The caller verifies the final Registry target."""
    from tools.publication_authority import approval_path

    binding, view = _reserved(first, admission, inputs, policy_raw, attestation_raw)
    need(release.release_policy(admission, binding) == release_policy_raw, "APPLICATION_RELEASE_POLICY")
    verify_cache_floor(cache, view, "APPLICATION")
    verified = _authenticate(inputs, policy_raw, attestation_raw, binding, first["proposal_raw"], first["evidence_raw"],
                             metadata_files, cache, None, digest(metadata_files["timestamp.json"]))
    _direct_pair(cache, view["namespace"], (approval_path(parse(approval_raw)["request_id"]),
                                           producer_path(*key(admission))), approval_raw)
    return verified["snapshot_version"], verified["timestamp_version"]
