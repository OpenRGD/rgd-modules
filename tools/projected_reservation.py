"""Owner-only, offline MOD-DIST-01B.1 adapter for the existing candidate ledger.

Provision the selection, independent rebuild, policy, tool archives, protected
trust cache, exact checkpoint and ledger locally. Never accept a report or
a callback from a publisher. This adapter cannot publish or grant authority.
"""
from copy import deepcopy
from pathlib import Path

from tuf.api.exceptions import RepositoryError
from tuf.api.metadata import Targets
from ledger_contract import LedgerContractError, decode
from proposal import digest, encode_proposal as encode, parse
import projected_build as pb

from tools.projected_review import admit_for_review
from tools.provenance_ledger_authority import require_builder_separation
from tools.release_ledger import CandidateLedger, LedgerError
from tools.review_trusted_candidate import cached_metadata, verify_target_bytes


def reserve_projected(owner, submission, *, request_raw, namespace, submitted_proposal_raw,
                      review_raw, metadata_files, cache_dir, bootstrap, timestamp_sha256,
                      ledger, checkpoint_raw, policy_raw, attestation_raw, tool_wheels):
    """Reserve one candidate or return its original receipt, never current eligibility.

    CandidateLedger serializes the writer. Its retry identity covers request,
    proposal and review bytes. Check the additional proof commitments on a
    historical retry without refreshing TUF or resurrecting a withdrawn key.
    """
    if any(type(x) is not bytes for x in (request_raw, submitted_proposal_raw, review_raw,
                                          checkpoint_raw, policy_raw, attestation_raw)):
        raise LedgerError("PROJECTED_INPUT_BYTES_REQUIRED")
    try:
        req = decode("ReleaseLedgerRequest", request_raw)
        decode("ReleaseLedgerCheckpoint", checkpoint_raw)
    except LedgerContractError as exc:
        raise LedgerError("PROJECTED_REQUEST_OR_CHECKPOINT_INVALID") from exc
    if req["operation"] != "RESERVE_CANDIDATE" or any(
            req[k] != getattr(owner, k) for k in ("module_id", "module_version")):
        raise LedgerError("PROJECTED_RESERVATION_SCOPE_ONLY")
    cache = Path(cache_dir)
    metadata = deepcopy(metadata_files)
    tools = deepcopy(tool_wheels)
    authorized = False

    def authorize(request, proposal, evidence, prior):
        nonlocal authorized
        if prior is not None:
            raise LedgerError("PROJECTED_RESERVATION_SCOPE_ONLY")
        try:
            build = pb.verify_projected_build(
                policy_raw=policy_raw, attestation_raw=attestation_raw,
                local_repository=owner.store, projection_raw=submission.projection_raw,
                submitted_proposal_raw=proposal, filename=submission.filename,
                wheel=submission.wheel, tool_wheels=tools)
        except ValueError as exc:
            raise LedgerError("PROJECTED_BUILD_REJECTED") from exc
        try:
            # Reuse the read-only review under the write lock. Its separate
            # read transaction sees the exact pre-reservation checkpoint.
            intake = admit_for_review(
                owner, submission, namespace=namespace, submitted_proposal_raw=proposal,
                review_raw=evidence, metadata_files=metadata, cache_dir=cache,
                bootstrap=bootstrap, timestamp_sha256=timestamp_sha256,
                ledger=ledger, checkpoint_raw=checkpoint_raw)
            require_builder_separation(cache, namespace, pb.policy_from_bytes(policy_raw))
            if any(build[k] != intake[k] for k in ("proposal_sha256", "inspection_sha256",
                                                   "projection_sha256", "module_id", "module_version")):
                raise LedgerError("PROJECTED_BUILD_BINDING_MISMATCH")
            # Direct Registry target in the same authenticated metadata view.
            top = cached_metadata(cache, "targets", Targets).signed
            path = f"build-reviews/{owner.module_id}/{owner.module_version}.json"
            report = encode(build)
            verify_target_bytes(top.targets.get(path), report)
        except LedgerError:
            raise
        except (RepositoryError, OSError, TypeError, KeyError, ValueError) as exc:
            raise LedgerError("PROJECTED_REVIEW_REJECTED") from exc
        authorized = True
        return encode(dict(
            profile=pb.CONTEXT, request_sha256=digest(request), review_target_sha256=digest(evidence),
            tuf_review_context=intake, provenance_review=build, provenance_review_sha256=digest(report),
            build_review_target=path, build_review_target_sha256=digest(report),
            builder_policy_sha256=digest(policy_raw), attestation_sha256=digest(attestation_raw),
            builder_key_separation_verified=True, publication_committed=False,
            installable=False, grants_authority=False))

    writer = CandidateLedger(ledger.path, ledger.catalog_id, ledger.ledger_id,
                             authorizer=authorize, minimum_checkpoint=checkpoint_raw)
    receipt = writer.apply(request_raw, submitted_proposal_raw, review_raw)
    if not authorized:
        _check_retry(ledger, receipt, owner, submission, namespace, checkpoint_raw,
                     timestamp_sha256, policy_raw, attestation_raw, tools)
    return receipt


def _check_retry(ledger, receipt, owner, submission, namespace, checkpoint_raw,
                 timestamp_sha256, policy_raw, attestation_raw, tools):
    """Match original proof commitments using the caller's retained ledger floor."""
    with ledger._transaction(False) as db:
        ledger._audit(db)
        row = db.execute("SELECT authority_raw FROM release_events WHERE request_id=?",
                         (receipt["request_id"],)).fetchone()
    if row is None or digest(row["authority_raw"]) != receipt["authority_context_sha256"]:
        raise LedgerError("PROJECTED_RETRY_CONTEXT_MISSING")
    try:
        ctx = parse(row["authority_raw"])
        tuf = ctx["tuf_review_context"]
        build = ctx["provenance_review"]
        if (ctx["profile"] == pb.CONTEXT and tuf["namespace"] == namespace
                and tuf["ledger_checkpoint_sha256"] == digest(checkpoint_raw)
                and tuf["timestamp_sha256"] == timestamp_sha256
                and tuf["source"] == dict(repository_uri=owner.repository_uri, git_commit=owner.git_commit)
                and tuf["recipe"] == owner.recipe
                and tuf["projection_sha256"] == owner.projection_sha256 == digest(submission.projection_raw)
                and tuf["wheel_filename"] == owner.rebuilt_filename == submission.filename
                and tuf["wheel_sha256"] == digest(submission.wheel) == digest(owner.rebuilt_wheel)
                and ctx["builder_policy_sha256"] == digest(policy_raw)
                and ctx["attestation_sha256"] == digest(attestation_raw)):
            inventory = pb.materials(submission.projection_raw, build["python"], tools)
            if build["materials_sha256"] == digest(encode(inventory)):
                return
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise LedgerError("PROJECTED_RETRY_MISMATCH") from exc
    raise LedgerError("PROJECTED_RETRY_MISMATCH")
