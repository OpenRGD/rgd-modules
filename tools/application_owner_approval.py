"""Authenticated application approval preparation, before ledger admission.

Reuse exact 4K/01F.2C replay, the shared application builder verifier and
the existing TUF publisher/Registry roles. No alternate trust root, signer,
reservation, writer, or install grant. A verified decision is not a
PublishedRelease receipt. The current writer does not accept this profile.
"""
from pathlib import Path
from dataclasses import dataclass

import application_build
import application_admission
import cli_distribution
from proposal import digest, encode_proposal as encode, parse, propose
from wheel_inspection import check_shape
from tuf.api.exceptions import LengthOrHashMismatchError
from tuf.api.metadata import Targets, Snapshot, Timestamp
from tools import application_intake as intake, application_source_resolution as resolution
from tools.review_publication import review_publication
from tools.review_trusted_candidate import (_verify_targets, cached_metadata,
                                           verify_target_bytes, need)
from tools.provenance_ledger_authority import require_builder_separation

ROOT = "rgd_profile-0.1.0-py3-none-any.whl"
VERSION = "0.1.0"
ROOT_SHA = "sha256:0a657954e77729a78f9a4ad7c289490eb4c7afa564bf3bdd624e278b11f345ff"
RESOLUTION = "sha256:7f9b7f6ddaaa7e12659a60d355bcdab52a40788c8d9a7471568a96fb40910e96"
FORMAT = "openrgd.application-owner-decision.v0.1-candidate"


@dataclass(frozen=True)
class OwnerSelection:
    """Trusted independent pins, not deserialized from submitted evidence."""
    module_id: str
    namespace: str
    decision_sha256: str
    builder_policy_sha256: str
    root_sha256: str
    timestamp_sha256: str


def _identity(module_id, namespace, inputs):
    need(module_id.startswith(namespace+".") and module_id in
         ("org.openrgd.profile", "org.example.profile"), "APPLICATION_IDENTITY_SCOPE")
    # Reuse the common passive external declaration only. Do not select
    # cli_distribution.prepare/bound_report or a CLI execution profile.
    manifest, descriptors = cli_distribution.declare(
        module_id=module_id, module_version=VERSION, display_name="RGD Profile",
        functional_roles=["model_tooling", "operator_interface"],
        extension_kind="openrgd.profile", package_name="rgd-profile",
        package_version=VERSION, dependencies=[])
    owner=application_admission.selection(inputs["selection_raw"], intake.SELECTION)
    raw=inputs["wheels"][ROOT]
    need(digest(raw)==ROOT_SHA, "APPLICATION_ROOT_PIN")
    claim=encode(owner["application"]["source"])
    proposal=encode(propose(manifest, descriptors, {"wheel":raw}, claim))
    review_publication(manifest, descriptors, {"wheel":raw}, claim, proposal)
    return manifest, descriptors, proposal


def propose_identity(*, source_inputs):
    """Actual proposed identity for the owner; unsigned, unallocated."""
    raw=resolution.prepare(**source_inputs)
    need(digest(raw)==RESOLUTION, "APPLICATION_RESOLUTION_PIN")
    manifest, descriptors, proposal=_identity("org.openrgd.profile","org.openrgd",
                                              source_inputs["intake_inputs"])
    return dict(manifest=manifest, descriptors=descriptors, proposal=proposal, resolution=raw)


def build_inputs(source_inputs):
    """Reconstruct #106's original signed material inputs, not a report."""
    inputs=source_inputs["intake_inputs"]
    owner=application_admission.selection(inputs["selection_raw"],intake.SELECTION)
    return dict(repo=inputs["application_repo"], source=owner["application"]["source"],
        filename=ROOT,wheel=inputs["wheels"][ROOT],reference_wheel=inputs["reference_wheels"][ROOT],
        python=owner["python"],producer_lock=inputs["lock"],
        dependencies={k:v for k,v in inputs["wheels"].items() if k!=ROOT},
        tool_wheels=inputs["tool_wheels"],
        handoff=encode(dict(scope="INDEPENDENT_REFERENCE_REVIEW",
            core_source_commit=owner["companion"]["source"]["git_commit"],
            core_wheel_sha256=digest(inputs["wheels"][owner["companion"]["filename"]]),
            producer_ci=owner["producer_ci"])))


def prepare(*, module_id, namespace, source_inputs, policy_raw, policy_sha256, attestation_raw):
    """Unsigned candidate decision for the existing independent signing roles.

    Both roles must choose the entire returned bytes. The proposal's choices
    never imply the signatures are present or that a release is admitted.
    """
    raw=resolution.prepare(**source_inputs)
    need(digest(raw)==RESOLUTION, "APPLICATION_RESOLUTION_PIN")
    resolved=parse(raw)
    inputs=source_inputs["intake_inputs"]
    manifest, descriptors, proposal=_identity(module_id,namespace,inputs)
    signed=application_build.verify(**build_inputs(source_inputs), policy_raw=policy_raw,
                         policy_sha256=policy_sha256,attestation_raw=attestation_raw)
    need(signed["builder_signature_verified"] is True, "APPLICATION_BUILDER")
    # Reuse the full source/technical replay. The actual historical annotated-doc
    # proof is independently pinned in the prior 4K intake. This is not a
    # new claim of current publisher or independent companion build authority.
    decisions=[dict(filename=r["filename"],wheel_sha256=r["wheel_sha256"],
                    disposition="ACCEPT_EXACT_SOURCE_CORRESPONDENCE_FOR_CANDIDATE_REVIEW",
                    publisher_verified=False,original_build_verified=False)
               for r in resolved["dependencies"]]
    held=[dict(filename=r["filename"],path=r["path"],sha256=r["sha256"],
               disposition="RETAIN_OPAQUE_DATA_ONLY_FOR_CANDIDATE_REVIEW")
          for r in resolved["held_documents"]]
    decision=encode(dict(schema_version=FORMAT,module_id=module_id,module_version=VERSION,
        publisher_namespace=namespace,proposal_sha256=digest(proposal),
        manifest_sha256=digest(manifest),resolution_sha256=digest(raw),
        registry_review_sha256=resolved["registry_review_sha256"],
        materials_sha256=resolved["materials_sha256"],lock_sha256=resolved["lock_sha256"],
        builder_policy_sha256=policy_sha256,attestation_sha256=digest(attestation_raw),
        builder_review_sha256=digest(encode(signed)),
        companion_wheel_sha256=digest(inputs["wheels"]["rgd-0.1.1-py3-none-any.whl"]),
        historical_origin_review_sha256=resolved["historical_origin_review_sha256"],
        alternative_dependency_decisions=decisions,held_document_decisions=held,
        scope="APPLICATION_CANDIDATE_REVIEW_ONLY",
        independent_companion_builder_required=True,
        publication_writer_adoption_required=True,
        publication_committed=False,installable=False,grants_authority=False))
    review=dict(schema_version="openrgd.registry-review-target.v0.1-candidate",
        module_id=module_id,module_version=VERSION,publisher_namespace=namespace,
        proposal_sha256=digest(proposal),inspection_sha256=digest(decision),
        disposition="REVIEWED_CANDIDATE",publication_committed=False,
        installable=False,grants_authority=False)
    check_shape("RegistryReviewTarget",review)
    return dict(manifest=manifest,descriptors=descriptors,proposal=proposal,
                decision=decision,review=encode(review),builder_review=encode(signed))


def decision_paths(module_id):
    return (f"application-approvals/{module_id}/{VERSION}.json",
            f"proposals/{module_id}/application-approval-{VERSION}.json")


def verify(owner, *, source_inputs, policy_raw, attestation_raw, decision_raw,
           metadata_files, cache_dir, bootstrap):
    """Replay original inputs, require two direct TUF commitments to one decision.

    An owner supplies independently provisioned root/timestamp and policy pins.
    Return authenticated review evidence only. No ledger writes.
    """
    need(type(owner) is OwnerSelection and digest(decision_raw)==owner.decision_sha256,
         "APPLICATION_OWNER_DECISION_PIN")
    stamp=metadata_files["timestamp.json"]
    need(digest(stamp)==owner.timestamp_sha256, "APPLICATION_OWNER_TIMESTAMP")
    cache=Path(cache_dir)
    root=bootstrap if bootstrap is not None else (cache/"root.json").read_bytes()
    need(digest(root)==owner.root_sha256, "APPLICATION_OWNER_ROOT")
    prepared=prepare(module_id=owner.module_id, namespace=owner.namespace,
        source_inputs=source_inputs,policy_raw=policy_raw,
        policy_sha256=owner.builder_policy_sha256,attestation_raw=attestation_raw)
    need(prepared["decision"]==decision_raw, "APPLICATION_OWNER_DECISION_DRIFT")
    review=parse(prepared["review"])
    snapshot,timestamp=_verify_targets(review,review,prepared["proposal"],prepared["review"],
                                    metadata_files,cache,bootstrap)
    need(digest((cache/"root.json").read_bytes())==owner.root_sha256
         and (cache/"timestamp.json").read_bytes()==stamp,"APPLICATION_OWNER_VIEW")
    require_builder_separation(cache,owner.namespace,parse(policy_raw))
    top=cached_metadata(cache,"targets",Targets).signed
    role="publisher-"+owner.namespace
    child=cached_metadata(cache,role,Targets).signed
    registry_path,publisher_path=decision_paths(owner.module_id)
    need(publisher_path not in top.targets and registry_path not in child.targets
         and [name for name,delegation in top.delegations.roles.items()
              if delegation.is_delegated_path(publisher_path)]==[role],
         "APPLICATION_OWNER_ROLE_SCOPE")
    try:
        # Recheck the retained signed snapshot commitments for both roles,
        # using the same direct-target rule as D.4E.
        cached_stamp=cached_metadata(cache,"timestamp",Timestamp).signed
        cached_snapshot=cached_metadata(cache,"snapshot",Snapshot).signed
        cached_stamp.snapshot_meta.verify_length_and_hashes((cache/"snapshot.json").read_bytes())
        for name in ("targets",role):
            cached_snapshot.meta[name+".json"].verify_length_and_hashes((cache/(name+".json")).read_bytes())
        verify_target_bytes(top.targets.get(registry_path),decision_raw)
        verify_target_bytes(child.targets.get(publisher_path),decision_raw)
    except LengthOrHashMismatchError as exc:
        raise ValueError("APPLICATION_OWNER_DECISION_COMMITMENT") from exc
    return encode(dict(schema_version="openrgd.application-owner-review.v0.1-candidate",
        module_id=owner.module_id,module_version=VERSION,decision_sha256=owner.decision_sha256,
        proposal_sha256=digest(prepared["proposal"]),review_sha256=digest(prepared["review"]),
        builder_review_sha256=digest(prepared["builder_review"]),
        trusted_root_sha256=owner.root_sha256,timestamp_sha256=owner.timestamp_sha256,
        snapshot_version=snapshot.version,timestamp_version=timestamp.version,
        publisher_decision_verified=True,registry_decision_verified=True,
        builder_signature_verified=True,builder_key_separation_verified=True,
        alternative_candidate_reviews_authenticated=7,held_candidate_review_authenticated=True,
        independent_companion_builder_verified=False,
        release="HOLD",registry_admitted=False,publication_committed=False,
        installable=False,grants_authority=False))
