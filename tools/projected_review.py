"""MOD-DIST-01B. Offline Registry intake of passive source projections.

Import with the separately pinned Core candidate. The owner provisions the
review selection, independent rebuild, trust state and exact ledger view.
No provider execution, signing, release reservation, or catalog publication.
"""
from dataclasses import dataclass
from pathlib import Path

from tuf.api.exceptions import RepositoryError
from tuf.api.metadata import Targets
from ledger_contract import decode
from passive import MANIFEST, RECIPE
from proposal import MAX_ARTIFACT, MAX_METADATA, digest, encode_proposal as encode, parse
from reconcile import VISUAL, review
from wheel_inspection import read_archive

from tools.release_ledger import scope_checkpoint
from tools.review_publication import review_publication
from tools.review_trusted_candidate import (
    TrustError, cached_metadata, review_trusted_candidate, verify_target_bytes,
)


class IntakeError(ValueError):
    """Fixed diagnostic. Never retry with a different recipe or older view."""


def need(condition, reason):
    if not condition:
        raise IntakeError(reason)


@dataclass(frozen=True)
class Selection:
    """Trusted local inputs. Never deserialize from a submission."""
    store: Path
    repository_uri: str
    git_commit: str
    module_id: str
    module_version: str
    recipe: str
    projection_sha256: str
    rebuilt_filename: str
    rebuilt_wheel: bytes


@dataclass(frozen=True)
class Submission:
    """Untrusted bytes. No policy, workspace locator or executable command."""
    projection_raw: bytes
    filename: str
    wheel: bytes


def _inspect(owner, submission):
    need(owner.recipe in (RECIPE, VISUAL), "UNSUPPORTED_RECIPE")
    raw, wheel = submission.projection_raw, submission.wheel
    need(type(raw) is bytes and 0 < len(raw) <= MAX_METADATA, "PROJECTION_LIMIT")
    for data in (wheel, owner.rebuilt_wheel):
        need(type(data) is bytes and 0 < len(data) <= MAX_ARTIFACT, "WHEEL_LIMIT")
    need(type(submission.filename) is str and submission.filename == owner.rebuilt_filename
         and wheel == owner.rebuilt_wheel, "INDEPENDENT_WHEEL_MISMATCH")
    need(digest(raw) == owner.projection_sha256, "PROJECTION_PIN_MISMATCH")
    claim = {"repository_uri": owner.repository_uri, "git_commit": owner.git_commit}
    try:
        # Core regenerates the projection from fixed Git paths and checks all
        # selected and generated package bytes before we reuse embedded data.
        result = review(owner.store, claim, owner.recipe, owner.projection_sha256,
                        raw, submission.filename, wheel)
        record = parse(raw)
        proposal = result["proposal"]
        root = record["package_root"] + "/"
        members = read_archive(wheel)
        manifest = members[root + MANIFEST]
        module = parse(manifest)
        paths = (module["extension_descriptors"][0]["path"],
                 module["command_facades"][0]["descriptor"]["path"])
        args = dict(manifest_raw=manifest, descriptor_bytes={p: members[root + p] for p in paths},
                    artifact_bytes={"wheel": wheel}, source_claim=encode(claim))
    except (ValueError, KeyError, TypeError, IndexError, OSError, RecursionError) as exc:
        raise IntakeError("PROJECTED_SOURCE_REJECTED") from exc
    need((proposal["module_id"], proposal["module_version"]) ==
         (owner.module_id, owner.module_version), "RELEASE_SELECTION_MISMATCH")
    need(result["source_projection_matched"] is True and result["review_status"] == "REVIEW_REQUIRED"
         and result["source_projection_sha256"] == digest(raw) and result["wheel_sha256"] == digest(wheel)
         and all(result[k] is False for k in ("release_admitted", "installable", "grants_authority")),
         "CORE_REVIEW_MISMATCH")
    report = {
        "status": "SOURCE_MATCH_ONLY",
        "module_id": owner.module_id, "module_version": owner.module_version,
        "source": claim, "git_tree": record["git_tree"], "recipe": owner.recipe,
        "projection_profile": record["schema_version"], "projection_sha256": digest(raw),
        "projection_size_bytes": len(raw), "selected_inputs": len(record["inputs"]),
        "generated_outputs": len(record["generators"]), "entry_point": record["entry_point"],
        "wheel_filename": submission.filename, "wheel_size_bytes": len(wheel),
        "wheel_sha256": digest(wheel), "reference_bytes_matched": True,
        "proposal_sha256": digest(encode(proposal)),
        "inspection_sha256": digest(encode(result["inspection"])),
        "publisher_delegation_verified": False, "registry_review_target_verified": False,
        "projection_target_verified": False, "build_provenance_verified": False,
        "dependency_resolution_verified": False, "host_compatibility_verified": False,
        "release_admitted": False, "publication_committed": False,
        "installable": False, "grants_authority": False,
    }
    return args, proposal, report


def review_source(owner, submission):
    """Generate an unsigned canonical proposal, checking the legacy catalog too."""
    args, proposal, report = _inspect(owner, submission)
    review_publication(**args, submitted_proposal_raw=encode(proposal))
    return dict(report, proposal=proposal)


def _check_ledger(ledger, checkpoint_raw, report):
    # Same audited read transaction as project_catalog. Compare the exact
    # owner-pinned view, including unrelated changes and retained tombstones.
    decode("ReleaseLedgerCheckpoint", checkpoint_raw)
    with ledger._transaction(False) as db:
        states, seq, head = ledger._audit(db)
        actual = scope_checkpoint(ledger.catalog_id, ledger.ledger_id, ledger.legacy_raw, seq, head)
        need(encode(actual) == checkpoint_raw, "LEDGER_VIEW_MISMATCH")
        state = states.get((report["module_id"], report["module_version"]))
        if state is not None:
            need(state["state_after"] != "REVOKED", "RELEASE_REVOKED")
            need(state["state_after"] != "WITHDRAWN", "RELEASE_WITHDRAWN")
            need(state["proposal_sha256"] == report["proposal_sha256"], "RELEASE_KEY_CONTENT_CONFLICT")
            raise IntakeError("RELEASE_ALREADY_RESERVED")
    return actual


def admit_for_review(owner, submission, *, namespace, submitted_proposal_raw,
                     review_raw, metadata_files, cache_dir, bootstrap,
                     timestamp_sha256, ledger, checkpoint_raw):
    """Read-only admission to review against a specific authenticated snapshot.

    Always replay the sources. A report, historical receipt or builder claim
    cannot be passed in lieu of the submitted bytes. TUF can update its own
    protected cache even if a later check refuses the review.
    """
    args, proposal, report = _inspect(owner, submission)
    need(owner.recipe == RECIPE, "HISTORICAL_REPLAY_ONLY")
    need(type(submitted_proposal_raw) is bytes and submitted_proposal_raw == encode(proposal),
         "SUBMITTED_PROPOSAL_MISMATCH")
    stamp = metadata_files.get("timestamp.json") if type(metadata_files) is dict else None
    need(type(stamp) is bytes and 0 < len(stamp) <= MAX_METADATA
         and digest(stamp) == timestamp_sha256, "TIMESTAMP_PIN_MISMATCH")
    cache = Path(cache_dir)
    try:
        trust = review_trusted_candidate(
            **args, filename=submission.filename, namespace=namespace,
            submitted_proposal_raw=submitted_proposal_raw, review_raw=review_raw,
            metadata_files=metadata_files, cache_dir=cache, bootstrap=bootstrap,
            prior_proposal_sha256=None)
        # Single owner, stable private cache. Require the exact refreshed
        # timestamp and a direct top-level projection target in the same view.
        need((cache / "timestamp.json").read_bytes() == stamp, "TIMESTAMP_VIEW_MISMATCH")
        top = cached_metadata(cache, "targets", Targets).signed
        path = f"projections/{owner.module_id}/{owner.module_version}.json"
        verify_target_bytes(top.targets.get(path), submission.projection_raw)
        need(trust["review_status"] == "REVIEWED_CANDIDATE_ONLY"
             and trust["publisher_delegation_verified"] is True
             and trust["registry_review_target_verified"] is True
             and trust["proposal_sha256"] == report["proposal_sha256"]
             and digest(encode(trust["inspection"])) == report["inspection_sha256"],
             "TRUST_BINDING_MISMATCH")
        root_sha256 = digest((cache / "root.json").read_bytes())
    except IntakeError:
        raise
    except (TrustError, RepositoryError, OSError, TypeError, KeyError, ValueError) as exc:
        raise IntakeError("AUTHENTICATED_REVIEW_REJECTED") from exc
    checkpoint = _check_ledger(ledger, checkpoint_raw, report)
    return dict(report, status="ADMITTED_FOR_REVIEW_ONLY", namespace=namespace,
                publisher_delegation_verified=True, registry_review_target_verified=True,
                projection_target_verified=True, projection_target=path,
                registry_review_sha256=digest(review_raw), trusted_root_sha256=root_sha256,
                timestamp_sha256=timestamp_sha256, timestamp_version=trust["tuf_timestamp_version"],
                snapshot_version=trust["tuf_snapshot_version"], checkpoint=checkpoint,
                ledger_checkpoint_sha256=digest(checkpoint_raw))
