"""Verify producer lock and publishing identities before existing release approval."""
from dataclasses import dataclass

from catalog_contract import key, need, select_preview
import dependency_origin as origin
from proposal import MAX_METADATA, digest
from published_release import decode, validate_pair
import target_evidence
from tools.target_review import TargetReview, review_policy, publish_reviewed


@dataclass(frozen=True)
class ProducerTarget:
    target: TargetReview
    producer_lock: bytes
    proofs: dict[str, bytes]


def assess_distribution(filename, root, python, producer_lock, wheels, publishers, proofs,
                        *, license_sha256=None):
    """Inspect actual producer bytes before any reservation. Partial coverage is diagnostic."""
    lock = origin.project_lock(filename, root, producer_lock)
    raw = target_evidence.generate(filename, root, python, lock, wheels, license_sha256=license_sha256)
    coverage = origin.inspect_publishers(wheels, publishers, proofs)
    candidate = ProducerTarget(TargetReview(python, lock, wheels, raw, license_sha256),
                               producer_lock, proofs)
    return candidate, dict(coverage, evidence_sha256=digest(raw), root_sha256=digest(root),
                           producer_lock_sha256=digest(producer_lock), runtime_lock_sha256=digest(lock),
                           producer_admitted=False, publication_committed=False, activation="HOLD")


def assess_service(repo, profile_raw, profile_sha256, filename, root, python, wheels, publishers, proofs,
                   *, mapping=None):
    """Join R04 selected Git data with D.4A closure and D.4B origin verification."""
    import service

    p = service.profile(profile_raw, profile_sha256)
    need(p["target"] == target_evidence.target(python)["profile"], "SERVICE_TARGET")
    selected = {row["source_path"]: service.selected_blob(repo, p["source"]["git_commit"], row)
                for row in p["inputs"]}
    files = service.project_files(p, selected)
    inputs = files["runtime.lock"], digest(files["LICENSE"])
    projection = service.check_wheel(p, files, filename, root)
    candidate, result = assess_distribution(filename, root, python, inputs[0], wheels, publishers,
                                            proofs, license_sha256=inputs[1])
    if mapping is not None:
        from consumer import map_scripts
        map_scripts(mapping["raw"], mapping["sha256"], profile_raw, mapping["manifest"],
                    mapping["descriptors"], root)
    reasons = ["SERVICE_BUILD_PROVENANCE_REQUIRED", "SERVICE_RESERVATION_REQUIRED"]
    if mapping is None:
        reasons.append("SCRIPT_MAPPING_REQUIRED")
    if result["missing"]:
        reasons.append("DEPENDENCY_PUBLISHERS_REQUIRED")
    return candidate, dict(result, source=p["source"], profile_sha256=profile_sha256,
                           profile_result=projection["result"], mapping_matched=mapping is not None,
                           entry_points=projection["entry_points"], reasons=reasons)


def _verify_set(root, owner_policy_raw, owner_policy_sha256, candidates):
    policy = origin.checked_policy(owner_policy_raw, owner_policy_sha256)
    need(type(candidates) in (tuple, list) and len(candidates) == len(policy["selections"])
         and all(type(c.target.evidence) is bytes and 0 < len(c.target.evidence) <= MAX_METADATA
                 for c in candidates)
         and {digest(c.target.evidence) for c in candidates}
         == {r["evidence_sha256"] for r in policy["selections"]}, "PRODUCER_SCOPE")
    for candidate in candidates:
        target = candidate.target
        origin.verify(owner_policy_raw, owner_policy_sha256, target.evidence, candidate.producer_lock,
                      root, target.lock, target.wheels, candidate.proofs)
    return [c.target for c in candidates]


def prepare_policy(pair, release_key, root, owner_policy_raw, owner_policy_sha256, candidates):
    """For the independently signed approval. Existing reservations are mandatory."""
    targets = _verify_set(root, owner_policy_raw, owner_policy_sha256, candidates)
    return review_policy(pair, release_key, root, owner_policy_raw, targets)


def publish_producer(*, owner_policy_raw, owner_policy_sha256, candidates, **publication):
    """Repeat origin checks and delegate all release writes and authorization to D.4A."""
    ledger = publication["ledger"]
    pair = validate_pair(*publication["prior"], ledger.catalog_id, ledger.ledger_id)
    approval = decode("PublicationApproval", publication["approval_raw"])
    admission = select_preview(pair[0], *key(approval))
    root = publication["inputs"]["artifact_bytes"][admission["artifact"]["slot_id"]]
    selected = _verify_set(root, owner_policy_raw, owner_policy_sha256, candidates)
    return publish_reviewed(owner_policy_raw=owner_policy_raw, targets=selected, **publication)
