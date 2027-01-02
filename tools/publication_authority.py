"""Recheck reservation evidence and a distinct Registry decision with existing trust."""
from pathlib import Path

from tuf.api.exceptions import RepositoryError
from tuf.api.metadata import Snapshot, Targets, Timestamp
import projected_build
import provenance
from catalog_contract import AdmissionError, key, need, verify_preview_artifact
from proposal import digest, encode_proposal as encode, parse
from tools.provenance_ledger_authority import require_builder_separation
from tools.review_trusted_candidate import (MAX_METADATA, cached_metadata,
                                            review_trusted_candidate, verify_target_bytes)


def approval_path(request_id):
    return f"publication-approvals/{request_id}.json"


def producer_path(module_id, module_version):
    """Distinct publication decision inside the existing publisher delegation."""
    return f"proposals/{module_id}/publish-{module_version}.json"


def _cached_bytes(cache, role):
    with (cache / (role + ".json")).open("rb") as stream:
        raw = stream.read(MAX_METADATA + 1)
    need(0 < len(raw) <= MAX_METADATA, "PUBLICATION_METADATA_LIMIT")
    return raw


def verify_cache_floor(cache, tuf, profile):
    # No new bootstrap, missing cache or local rollback to a pre-reservation view.
    retained = cached_metadata(cache, "timestamp", Timestamp).signed
    retained_snapshot = cached_metadata(cache, "snapshot", Snapshot).signed
    need(retained.version >= tuf["timestamp_version"] and retained_snapshot.version >= tuf["snapshot_version"]
         and (retained.version != tuf["timestamp_version"]
              or digest(_cached_bytes(cache, "timestamp")) == tuf["timestamp_sha256"]), profile + "_CACHE_FLOOR")
    # TUF persists the timestamp before fetching its snapshot. A partial
    # refresh can leave the older snapshot in place. Keep both rollback floors
    # and require the complete committed view after refresh below.
    need(retained_snapshot.version <= retained.snapshot_meta.version, profile + "_CACHE_ORDER")
    if retained_snapshot.version == retained.snapshot_meta.version:
        retained.snapshot_meta.verify_length_and_hashes(_cached_bytes(cache, "snapshot"))


def verify_approval(first, admission, approval_raw, *, inputs, policy_raw, attestation_raw,
                    projection_raw, metadata_files, timestamp_sha256, cache_dir, release_policy_raw=None):
    """Owner-provisioned policy, pin and existing private review cache. No bootstrap.

    CLI and application profiles replay their own source, build and target evidence.
    Reopen that exact trusted context, verify signature and wheel again, and
    require a later, authenticated decision with the same trust root.
    """
    try:
        ctx = parse(first["authority_raw"])
        standalone = ctx["profile"] == "TUF_AND_ON_DEMAND_CLI_V01_CANDIDATE"
        application = ctx["profile"] == "TUF_AND_APPLICATION_BUILD_PAIR_V01_CANDIDATE"
        need(application or standalone or ctx["profile"] in (projected_build.CONTEXT, "TUF_AND_BUILD_PROVENANCE_REVIEW_CANDIDATE"),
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
        need(digest((cache / "root.json").read_bytes()) == tuf["trusted_root_sha256"], "PUBLICATION_ROOT")
        projected = ctx["profile"] == projected_build.CONTEXT
        if application:
            from tools.application_publication import verify_application_approval
            snapshot, timestamp = verify_application_approval(
                first, admission, approval_raw, release_policy_raw, inputs=inputs, policy_raw=policy_raw,
                attestation_raw=attestation_raw, metadata_files=metadata_files, cache=cache)
            policy = parse(policy_raw)
        elif standalone:
            from tools.cli_publication import verify_cli_approval
            snapshot, timestamp = verify_cli_approval(
                first, admission, approval_raw, release_policy_raw, inputs=inputs, policy_raw=policy_raw,
                attestation_raw=attestation_raw, metadata_files=metadata_files, cache=cache)
            policy = parse(policy_raw)
        else:
            verify_preview_artifact(admission, inputs["artifact_bytes"][admission["artifact"]["slot_id"]])
            policy = (projected_build if projected else provenance).policy_from_bytes(policy_raw)
            _, payload = provenance.verify_envelope(attestation_raw, policy)
            need(key(policy) == key(admission) and digest(payload) == report["statement_sha256"]
                 and digest(bytes.fromhex(policy["builder_public_key"])) == report["builder_public_key_sha256"],
                 "PUBLICATION_STATEMENT")
            need(set(inputs) == {"manifest_raw", "descriptor_bytes", "artifact_bytes", "source_claim", "filename"},
                 "PUBLICATION_INPUT_SET")
            trust = review_trusted_candidate(
                **inputs, submitted_proposal_raw=first["proposal_raw"], review_raw=first["evidence_raw"],
                namespace=review["publisher_namespace"], metadata_files=metadata_files,
                cache_dir=cache, bootstrap=None, prior_proposal_sha256=admission["proposal_sha256"])
            need(digest(encode(trust["inspection"])) == admission["inspection_sha256"], "PUBLICATION_INSPECTION")
            snapshot, timestamp = trust["tuf_snapshot_version"], trust["tuf_timestamp_version"]
        need(timestamp > tuf["timestamp_version"] and snapshot > tuf["snapshot_version"]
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
    except (RepositoryError, OSError, TypeError, KeyError, ValueError, AttributeError, ImportError, IndexError) as exc:
        raise AdmissionError("PUBLICATION_APPROVAL_REJECTED") from exc
