"""Recheck reservation evidence and a distinct Registry decision with existing trust."""
from pathlib import Path

from tuf.api.exceptions import RepositoryError
from tuf.api.metadata import Targets
import projected_build
import provenance
from catalog_contract import AdmissionError, key, need, verify_preview_artifact
from proposal import digest, encode_proposal as encode, parse
from tools.provenance_ledger_authority import require_builder_separation
from tools.review_trusted_candidate import (MAX_METADATA, cached_metadata,
                                            review_trusted_candidate, verify_target_bytes)


def approval_path(request_id):
    return f"publication-approvals/{request_id}.json"


def verify_approval(first, admission, approval_raw, *, inputs, policy_raw, attestation_raw,
                    projection_raw, metadata_files, timestamp_sha256, cache_dir):
    """Owner-provisioned policy, pin and existing private review cache. No bootstrap.

    Source membership and independent comparison were verified at reservation.
    Reopen that exact trusted context, verify signature and wheel again, and
    require a later, authenticated decision with the same trust root.
    """
    try:
        ctx = parse(first["authority_raw"])
        need(ctx["profile"] in (projected_build.CONTEXT, "TUF_AND_BUILD_PROVENANCE_REVIEW_CANDIDATE"),
             "PUBLICATION_PROFILE_UNSUPPORTED")
        review = parse(first["evidence_raw"])
        tuf = ctx["tuf_review_context"]
        report = ctx["provenance_review"]
        cache = Path(cache_dir)
        stamp = metadata_files["timestamp.json"]
        need(type(stamp) is bytes and 0 < len(stamp) <= MAX_METADATA
             and digest(stamp) == timestamp_sha256, "PUBLICATION_TIMESTAMP_PIN")
        need(type(policy_raw) is bytes and type(attestation_raw) is bytes
             and digest(policy_raw) == admission["builder_policy_sha256"]
             and digest(attestation_raw) == admission["attestation_sha256"], "PUBLICATION_PROOF_DRIFT")
        verify_preview_artifact(admission, inputs["artifact_bytes"][admission["artifact"]["slot_id"]])
        projected = ctx["profile"] == projected_build.CONTEXT
        policy = (projected_build if projected else provenance).policy_from_bytes(policy_raw)
        _, payload = provenance.verify_envelope(attestation_raw, policy)
        need(key(policy) == key(admission) and digest(payload) == report["statement_sha256"]
             and digest(bytes.fromhex(policy["builder_public_key"])) == report["builder_public_key_sha256"],
             "PUBLICATION_STATEMENT")
        need(set(inputs) == {"manifest_raw", "descriptor_bytes", "artifact_bytes", "source_claim", "filename"},
             "PUBLICATION_INPUT_SET")
        need(digest((cache / "root.json").read_bytes()) == tuf["trusted_root_sha256"], "PUBLICATION_ROOT")
        trust = review_trusted_candidate(
            **inputs, submitted_proposal_raw=first["proposal_raw"], review_raw=first["evidence_raw"],
            namespace=review["publisher_namespace"], metadata_files=metadata_files,
            cache_dir=cache, bootstrap=None, prior_proposal_sha256=admission["proposal_sha256"])
        need(trust["tuf_timestamp_version"] > tuf["timestamp_version"]
             and trust["tuf_snapshot_version"] > tuf["snapshot_version"]
             and digest(encode(trust["inspection"])) == admission["inspection_sha256"]
             and (cache / "timestamp.json").read_bytes() == stamp
             and digest((cache / "root.json").read_bytes()) == tuf["trusted_root_sha256"],
             "PUBLICATION_REVIEW_VIEW")
        require_builder_separation(cache, review["publisher_namespace"], policy)
        top = cached_metadata(cache, "targets", Targets).signed
        path = approval_path(parse(approval_raw)["request_id"])
        verify_target_bytes(top.targets.get(path), approval_raw)
        if projected:
            need(type(projection_raw) is bytes and digest(projection_raw) == report["projection_sha256"],
                 "PUBLICATION_PROJECTION")
            verify_target_bytes(top.targets.get(tuf["projection_target"]), projection_raw)
            verify_target_bytes(top.targets.get(ctx["build_review_target"]), encode(report))
        else:
            need(projection_raw is None, "UNEXPECTED_PROJECTION")
        return stamp, (cache / "targets.json").read_bytes()
    except AdmissionError:
        raise
    except (RepositoryError, OSError, TypeError, KeyError, ValueError, AttributeError) as exc:
        raise AdmissionError("PUBLICATION_APPROVAL_REJECTED") from exc
