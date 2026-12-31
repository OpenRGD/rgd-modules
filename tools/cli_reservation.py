"""Owner-only offline CLI reservation in CandidateLedger. No publication or execution."""
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from tuf.api.exceptions import RepositoryError
from tuf.api.metadata import Targets
from admission import project_admission
import cli_distribution as cli
import dependency_origin as origin
from ledger_contract import decode, make_receipt
import producer_build as build
from proposal import MAX_METADATA, digest, encode_proposal as encode, parse

from tools.project_catalog import project_catalog
from tools.provenance_ledger_authority import require_builder_separation
from tools.release_ledger import CandidateLedger, LedgerError, require
from tools.review_publication import review_publication
from tools.review_trusted_candidate import _verify_targets, cached_metadata, verify_target_bytes


@dataclass(frozen=True)
class Selection:
    """Independent owner pins. Never deserialize from publisher input."""
    module_id: str
    module_version: str
    namespace: str
    binding_sha256: str
    builder_policy_sha256: str
    owner_policy_sha256: str
    timestamp_sha256: str


def review_cli(*, inputs, manifest_raw, descriptor_bytes, binding_raw, binding_sha256, namespace,
               policy_raw, policy_sha256, attestation_raw, owner_policy_raw, owner_policy_sha256, proofs):
    """Regenerate the two direct Registry targets. No ledger, key or report input."""
    materials, evidence, signed = build.verify_with_materials(
        **inputs, policy_raw=policy_raw, policy_sha256=policy_sha256, attestation_raw=attestation_raw)
    wheel = inputs["wheel"]
    proposal, binding = cli.prepare(manifest_raw, descriptor_bytes, wheel, materials)
    cli.check_binding(binding, binding_raw, binding_sha256)
    review = cli.review_target(binding, namespace)
    slot = parse(proposal)["artifact_commitments"][0]["slot_id"]
    review_publication(manifest_raw, descriptor_bytes, {slot: wheel}, encode(inputs["source"]), proposal)
    policy = origin.checked_policy(owner_policy_raw, owner_policy_sha256)
    require(len(policy["selections"]) == 1 and policy["base_policy_sha256"] == digest(encode(signed)),
            "CLI_OWNER_POLICY_SCOPE")
    lock = inputs["producer_lock"]
    runtime = origin.project_lock(inputs["filename"], wheel, lock)
    result = origin.verify(owner_policy_raw, owner_policy_sha256, evidence, lock, wheel, runtime,
                           inputs["dependencies"], proofs)
    require(len(result["verified"]) == len(inputs["dependencies"]) and not result["missing"],
            "CLI_DEPENDENCY_COVERAGE")
    report = cli.provenance_report(parse(binding), parse(materials), signed, result)
    return dict(submitted_proposal_raw=proposal, review_raw=review, build_raw=encode(report),
                materials=materials, signed=signed, publishers=result)


def _fingerprint(owner, checkpoint_raw, bundle, metadata, bootstrap):
    """Commit extra input bytes for historical retry. Local paths are not identities."""
    def hashes(items):
        return {k: digest(v) for k, v in items.items()}

    inputs = bundle["inputs"]
    require(set(inputs) == {"repo", "source", "filename", "wheel", "reference_wheel", "python",
                            "producer_lock", "dependencies", "tool_wheels", "handoff"}, "CLI_INPUT_SET")
    return digest(encode(dict(
        pins=vars(owner), checkpoint=digest(checkpoint_raw),
        bootstrap=digest(bootstrap) if bootstrap is not None else None, metadata=hashes(metadata),
        source=inputs["source"], filename=inputs["filename"], python=inputs["python"],
        materials=hashes({k: inputs[k] for k in ("wheel", "reference_wheel", "producer_lock", "handoff")}),
        dependencies=hashes(inputs["dependencies"]), tools=hashes(inputs["tool_wheels"]),
        proofs=hashes(bundle["proofs"]), descriptors=hashes(bundle["descriptor_bytes"]),
        documents=hashes({k: bundle[k] for k in ("manifest_raw", "binding_raw", "policy_raw",
                                                 "attestation_raw", "owner_policy_raw")}),
    )))


def _retry(ledger, receipt, fingerprint):
    with ledger._transaction(False) as db:
        ledger._audit(db)
        row = db.execute("SELECT authority_raw FROM release_events WHERE request_id=?",
                         (receipt["request_id"],)).fetchone()
        require(row is not None and digest(row[0]) == receipt["authority_context_sha256"], "CLI_RETRY_CONTEXT")
        ctx = parse(row[0])
        require(ctx["profile"] == cli.CONTEXT and ctx["tuf_review_context"]["inputs_sha256"] == fingerprint,
                "CLI_RETRY_MISMATCH")


def reserve_cli(owner, *, ledger, checkpoint_raw, manifests, request_raw, submitted_proposal_raw, review_raw,
                metadata_files, cache_dir, bootstrap, inputs, manifest_raw, descriptor_bytes, binding_raw,
                policy_raw, attestation_raw, owner_policy_raw, proofs):
    """Reserve one candidate. A matching retry returns only its original historical receipt.

    The maintainer provides the local Git store, independent rebuild, archives, policies,
    protected cache, exact checkpoint, previous manifest set and selection. One cache writer.
    """
    try:
        req = decode("ReleaseLedgerRequest", request_raw)
        cp = decode("ReleaseLedgerCheckpoint", checkpoint_raw)
        key = owner.module_id, owner.module_version
        require(req["operation"] == "RESERVE_CANDIDATE" and (req["module_id"], req["module_version"]) == key,
                "CLI_RESERVATION_SCOPE")
        metadata = deepcopy(metadata_files)
        stamp = metadata["timestamp.json"]
        require(type(stamp) is bytes and 0 < len(stamp) <= MAX_METADATA
                and digest(stamp) == owner.timestamp_sha256, "CLI_TIMESTAMP_PIN")
        cache = Path(cache_dir)
        prior_manifests = deepcopy(manifests)
        bundle = deepcopy(dict(inputs=inputs, manifest_raw=manifest_raw, descriptor_bytes=descriptor_bytes,
                               binding_raw=binding_raw, policy_raw=policy_raw, attestation_raw=attestation_raw,
                               owner_policy_raw=owner_policy_raw, proofs=proofs))
        fingerprint = _fingerprint(owner, checkpoint_raw, bundle, metadata, bootstrap)
        fresh = False

        def authorize(request, proposal, evidence, prior):
            nonlocal fresh
            require(prior is None, "CLI_RESERVATION_SCOPE")
            # The serialized ledger writer prevents changes between this audited
            # read and commit. Require the exact complete pre-write catalog.
            before = parse(project_catalog(ledger, prior_manifests))
            require(encode(before["checkpoint"]) == checkpoint_raw, "CLI_CHECKPOINT_DRIFT")
            require(len(before["entries"]) < 16, "CLI_CATALOG_FULL")
            checked = review_cli(**bundle, binding_sha256=owner.binding_sha256, namespace=owner.namespace,
                                 policy_sha256=owner.builder_policy_sha256, owner_policy_sha256=owner.owner_policy_sha256)
            require(proposal == checked["submitted_proposal_raw"] and evidence == checked["review_raw"],
                    "CLI_REVIEW_COMMITMENT")
            snapshot, timestamp = _verify_targets(
                parse(checked["review_raw"]), parse(evidence), proposal, evidence, metadata, cache, bootstrap,
                cli_mapping=binding_raw)
            require((cache / "timestamp.json").read_bytes() == stamp, "CLI_TIMESTAMP_VIEW")
            require_builder_separation(cache, owner.namespace, parse(policy_raw))
            suffix = f"{owner.module_id}/{owner.module_version}"
            path = "build-reviews/" + suffix + ".json"
            top = cached_metadata(cache, "targets", Targets).signed
            verify_target_bytes(top.targets.get(path), checked["build_raw"])
            tuf = dict(checkpoint=cp, inputs_sha256=fingerprint, namespace=owner.namespace,
                       trusted_root_sha256=digest((cache / "root.json").read_bytes()),
                       timestamp_sha256=owner.timestamp_sha256, snapshot_version=snapshot.version,
                       timestamp_version=timestamp.version, publisher_delegation_verified=True,
                       registry_review_target_verified=True, build_target_verified=True,
                       mapping_target_verified=True, mapping_target=cli.mapping_target(*key),
                       mapping_sha256=owner.binding_sha256, build_target=path,
                       build_sha256=digest(checked["build_raw"]))
            context = encode(dict(
                profile=cli.CONTEXT, request_sha256=digest(request), review_target_sha256=digest(evidence),
                tuf_review_context=tuf, materials=parse(checked["materials"]), builder_review=checked["signed"],
                provenance_review=parse(checked["build_raw"]), provenance_review_sha256=tuf["build_sha256"],
                publisher_review=checked["publishers"], builder_policy_sha256=owner.builder_policy_sha256,
                attestation_sha256=digest(attestation_raw), builder_key_separation_verified=True,
                publication_committed=False, installable=False, grants_authority=False))
            # Refuse incompatible writer/reader combinations before any insert.
            receipt = make_receipt(req, request, context, cp["event_sequence"] + 1, cp["event_sha256"], None)
            admission = project_admission(manifest_raw=manifest_raw, proposal_raw=proposal, review_raw=evidence,
                                          receipt_raw=encode(receipt), authority_raw=context)
            require(len(encode(before)) + len(encode(admission)) + 512 <= MAX_METADATA, "CLI_CATALOG_LIMIT")
            fresh = True
            return context

        writer = CandidateLedger(ledger.path, ledger.catalog_id, ledger.ledger_id,
                                 authorizer=authorize, minimum_checkpoint=checkpoint_raw)
        receipt = writer.apply(request_raw, submitted_proposal_raw, review_raw)
        if not fresh:
            _retry(ledger, receipt, fingerprint)
        return receipt
    except LedgerError:
        raise
    except (RepositoryError, OSError, TypeError, KeyError, ValueError, IndexError, AttributeError) as exc:
        raise LedgerError("CLI_RESERVATION_REJECTED") from exc
