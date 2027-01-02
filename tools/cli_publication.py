"""D.4E offline decision over a previously reserved on-demand CLI.

No signing, ledger creation, installation or activation. The sole publication
writer remains published_catalog.publish. The reviewer supplies local inputs.
"""
from dataclasses import dataclass

from tuf.api.metadata import Snapshot, Targets, Timestamp
from catalog_contract import key, need, select_preview, verify_preview_artifact
from ledger_contract import checked as check_ledger
import cli_distribution as cli
import cli_runtime_profile as runtime
from proposal import MAX_METADATA, digest, encode_proposal as encode, parse
from published_release import approval_bytes
from target_evidence import release_policy
from tools.cli_reservation import Selection, review_cli
from tools.review_trusted_candidate import _verify_targets, cached_metadata, verify_target_bytes


@dataclass(frozen=True)
class CliEvidence:
    """Original D.4D owner selection and raw evidence. Never take paths or pins from a publisher."""
    owner: Selection
    inputs: dict
    manifest_raw: bytes
    descriptor_bytes: dict
    binding_raw: bytes
    owner_policy_raw: bytes
    proofs: dict


@dataclass(frozen=True)
class ProfiledCliEvidence(CliEvidence):
    """The owner pins a separately reviewed declaration for this exact release."""
    profile_raw: bytes
    profile_sha256: str


def producer_path(module_id, module_version):
    """Separate from the proposal and cli- mapping, within the same delegation."""
    return f"proposals/{module_id}/publish-{module_version}.json"


def _replay(first, admission, evidence, policy_raw, attestation_raw):
    ctx = parse(first["authority_raw"])
    owner = evidence.owner
    need(ctx["profile"] == cli.CONTEXT, "PUBLICATION_PROFILE_UNSUPPORTED")
    tuf = ctx["tuf_review_context"]
    need(type(policy_raw) is bytes and type(attestation_raw) is bytes and type(evidence.manifest_raw) is bytes
         and type(evidence.inputs) is dict and "wheel" in evidence.inputs
         and key(admission) == (owner.module_id, owner.module_version)
         and owner.namespace == tuf["namespace"] and owner.timestamp_sha256 == tuf["timestamp_sha256"]
         and owner.binding_sha256 == admission["inspection_sha256"]
         and owner.builder_policy_sha256 == admission["builder_policy_sha256"]
         and owner.owner_policy_sha256 == ctx["provenance_review"]["owner_policy_sha256"]
         and digest(attestation_raw) == admission["attestation_sha256"]
         and digest(evidence.manifest_raw) == admission["manifest_sha256"], "CLI_RESERVATION_SCOPE")
    verify_preview_artifact(admission, evidence.inputs["wheel"])
    # Repeat Git, reference wheel, DSSE, D.4A closure and D.4B publisher checks.
    # No caller-supplied report or claim of a successful earlier review.
    checked = review_cli(
        inputs=evidence.inputs, manifest_raw=evidence.manifest_raw, descriptor_bytes=evidence.descriptor_bytes,
        binding_raw=evidence.binding_raw, binding_sha256=owner.binding_sha256, namespace=owner.namespace,
        policy_raw=policy_raw, policy_sha256=owner.builder_policy_sha256, attestation_raw=attestation_raw,
        owner_policy_raw=evidence.owner_policy_raw, owner_policy_sha256=owner.owner_policy_sha256,
        proofs=evidence.proofs)
    need(checked["submitted_proposal_raw"] == first["proposal_raw"]
         and checked["review_raw"] == first["evidence_raw"]
         and checked["materials"] == encode(ctx["materials"])
         and encode(checked["signed"]) == encode(ctx["builder_review"])
         and encode(checked["publishers"]) == encode(ctx["publisher_review"])
         and checked["build_raw"] == encode(ctx["provenance_review"]), "CLI_EVIDENCE_DRIFT")
    python = ctx["materials"]["target"]["python"]
    proof = checked["signed"]["evidence_sha256"]
    if type(evidence) is ProfiledCliEvidence:
        # Prepare and commit share this path. The producer cannot pick a
        # replacement target, profile pin or alternate interpretation.
        return runtime.release_policy(admission, owner.owner_policy_sha256, python, proof,
                                      profile_raw=evidence.profile_raw, profile_sha256=evidence.profile_sha256)
    return release_policy(owner.owner_policy_sha256, digest(encode(admission)), {python: proof})


def prepare_cli_approval(ledger, manifests, *, prior, request_id, inputs, policy_raw, attestation_raw):
    """Read an audited view. Return unsigned (release_policy_raw, approval_raw) for both roles."""
    from tools.published_catalog import _snapshot

    need(prior is not None, "RETAINED_PAIR_REQUIRED")
    need(type(inputs) in (CliEvidence, ProfiledCliEvidence) and type(inputs.owner) is Selection,
         "CLI_EVIDENCE_REQUIRED")
    check_ledger("Uuid", request_id)
    release = inputs.owner.module_id, inputs.owner.module_version
    with ledger._transaction(False) as db:
        raw, pair = _snapshot(ledger, db, manifests, prior)
        need(raw == prior, "STALE_CLI_APPROVAL_VIEW")
        admission = select_preview(pair[0], *release)
        need(not db.execute("SELECT 1 FROM release_events WHERE request_id=?", (request_id,)).fetchone(),
             "PUBLICATION_REQUEST_CONFLICT")
        first = db.execute("SELECT * FROM release_events WHERE seq=?",
                           (admission["reservation_event_sequence"],)).fetchone()
        policy = _replay(first, admission, inputs, policy_raw, attestation_raw)
        return policy, approval_bytes(pair, *release, request_id, digest(policy))


def _cached_bytes(cache, role):
    with (cache / (role + ".json")).open("rb") as stream:
        raw = stream.read(MAX_METADATA + 1)
    need(0 < len(raw) <= MAX_METADATA, "CLI_METADATA_LIMIT")
    return raw


def verify_cli_approval(first, admission, approval_raw, release_policy_raw, *, inputs, policy_raw,
                        attestation_raw, metadata_files, cache):
    """Called under the existing writer lock. The direct approval is verified by the caller."""
    need(type(inputs) in (CliEvidence, ProfiledCliEvidence) and type(inputs.owner) is Selection,
         "PUBLICATION_PROFILE_UNSUPPORTED")
    policy = _replay(first, admission, inputs, policy_raw, attestation_raw)
    need(policy == release_policy_raw and digest(policy) == parse(approval_raw)["release_policy_sha256"],
         "CLI_RELEASE_POLICY")
    ctx = parse(first["authority_raw"])
    tuf = ctx["tuf_review_context"]
    # No new bootstrap, missing cache or local rollback to a pre-reservation view.
    retained = cached_metadata(cache, "timestamp", Timestamp).signed
    retained_snapshot = cached_metadata(cache, "snapshot", Snapshot).signed
    need(retained.version >= tuf["timestamp_version"] and retained_snapshot.version >= tuf["snapshot_version"]
         and (retained.version != tuf["timestamp_version"]
              or digest(_cached_bytes(cache, "timestamp")) == tuf["timestamp_sha256"]), "CLI_CACHE_FLOOR")
    # TUF persists the timestamp before fetching its snapshot. A partial
    # refresh can leave the older snapshot in place. Keep both rollback floors
    # and require the complete committed view after refresh below.
    need(retained_snapshot.version <= retained.snapshot_meta.version, "CLI_CACHE_ORDER")
    if retained_snapshot.version == retained.snapshot_meta.version:
        retained.snapshot_meta.verify_length_and_hashes(_cached_bytes(cache, "snapshot"))
    expected = cli.review_target(inputs.binding_raw, tuf["namespace"])
    snapshot, timestamp = _verify_targets(
        parse(expected), parse(first["evidence_raw"]), first["proposal_raw"], first["evidence_raw"],
        metadata_files, cache, None, cli_mapping=inputs.binding_raw)
    # Verify both signatures on the same canonical decision, not just the
    # proposal and mapping. No top-level shortcut or overlapping publisher.
    role = "publisher-" + tuf["namespace"]
    top = cached_metadata(cache, "targets", Targets).signed
    producer = cached_metadata(cache, role, Targets).signed
    path = producer_path(*key(admission))
    need(path not in top.targets and [name for name, delegation in top.delegations.roles.items()
         if delegation.is_delegated_path(path)] == [role], "CLI_PRODUCER_SCOPE")
    timestamp.snapshot_meta.verify_length_and_hashes(_cached_bytes(cache, "snapshot"))
    for name in ("targets", role):
        snapshot.meta[name + ".json"].verify_length_and_hashes(_cached_bytes(cache, name))
    verify_target_bytes(producer.targets.get(path), approval_raw)
    verify_target_bytes(top.targets.get(tuf["build_target"]), encode(ctx["provenance_review"]))
    return snapshot.version, timestamp.version
