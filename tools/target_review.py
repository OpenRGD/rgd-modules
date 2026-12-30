"""Registry-side review for the existing offline publication decision."""
from dataclasses import dataclass

from catalog_contract import key, need, select_preview, verify_preview_artifact
from proposal import MAX_METADATA, digest, encode_proposal as encode
from published_release import decode, validate_pair
from target_evidence import release_policy, verify
from tools.published_catalog import publish


@dataclass(frozen=True)
class TargetReview:
    """The owner selects Python, exact lock and source license independently."""
    python: str
    lock: bytes
    wheels: dict[str, bytes]
    evidence: bytes
    license_sha256: str | None = None


def review_policy(pair, release_key, root, owner_policy_raw, targets):
    """Prepare the policy bytes for approval_bytes. This function cannot sign."""
    need(type(owner_policy_raw) is bytes and 0 < len(owner_policy_raw) <= MAX_METADATA
         and type(targets) in (list, tuple) and 1 <= len(targets) <= 8, "TARGET_SCOPE")
    admission = select_preview(pair[0], *release_key)
    verify_preview_artifact(admission, root)
    selected = {}
    for item in targets:
        need(item.python not in selected and type(item.evidence) is bytes
             and 0 < len(item.evidence) <= MAX_METADATA, "TARGET_SELECTION")
        # No producer digest is trusted. Reproduce the entire evidence from
        # the reviewed bytes before committing its digest to a policy.
        sha = digest(item.evidence)
        verify(item.evidence, sha, admission["artifact"]["filename"], root, item.python,
               item.lock, item.wheels, license_sha256=item.license_sha256)
        selected[item.python] = sha
    return release_policy(digest(owner_policy_raw), digest(encode(admission)), selected)


def publish_reviewed(*, owner_policy_raw, targets, **publication):
    """Recheck the reviewed inputs, then delegate to the single transactional writer."""
    ledger = publication["ledger"]
    pair = validate_pair(*publication["prior"], ledger.catalog_id, ledger.ledger_id)
    approval = decode("PublicationApproval", publication["approval_raw"])
    release_key = key(approval)
    admission = select_preview(pair[0], *release_key)
    root = publication["inputs"]["artifact_bytes"][admission["artifact"]["slot_id"]]
    policy = review_policy(pair, release_key, root, owner_policy_raw, targets)
    need(policy == publication["release_policy_raw"] and digest(policy) == approval["release_policy_sha256"],
         "TARGET_PUBLICATION_POLICY")
    return publish(**publication)
