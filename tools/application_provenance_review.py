"""Registry-side review over the exact 4K and #21 evidence. No writer."""
import application_admission as application
import application_provenance as builds
import dependency_origin
from proposal import MAX_METADATA, digest, encode_proposal as encode, parse
from provenance import need
import review_annotated_doc_origin as origin
from tools import application_intake as intake, application_source_resolution as source
from tools.provenance_ledger_authority import require_builder_separation

FORMAT = "openrgd.registry-application-provenance.v0.1-candidate"
RESOLUTION = "sha256:7f9b7f6ddaaa7e12659a60d355bcdab52a40788c8d9a7471568a96fb40910e96"


def _publisher(wheels, proof_raw, origin_raw):
    """Check one historical external publisher using the independently selected #106 identity."""
    need(type(origin_raw) is bytes and len(origin_raw) <= MAX_METADATA
         and digest(origin_raw) == intake.ORIGIN, "APPLICATION_ORIGIN_REPORT")
    record = parse(origin_raw)
    need(type(proof_raw) is bytes and 0 < len(proof_raw) <= MAX_METADATA
         and digest(proof_raw) == record["proof_sha256"] and record["publisher"] == origin.PIN
         and record["closure_publishers_verified"] is False, "APPLICATION_ORIGIN_SCOPE")
    name = origin.FILENAME
    pin = dict(origin.PIN, provenance_sha256=record["proof_sha256"])
    verified = dependency_origin.inspect_publishers({name: wheels[name]}, [pin], {name: proof_raw})
    need(encode(verified) == encode(record["review"]) and len(verified["verified"]) == 1,
         "APPLICATION_ORIGIN_MISMATCH")
    return verified["verified"][0]


def check_roles(policy_pins, proofs, *, cache, namespace):
    """Use only the reviewer's existing protected, refreshed TUF cache."""
    need(cache is not None and type(namespace) is str and namespace, "APPLICATION_ROLE_CACHE")
    for role in builds.ROLES:
        raw = proofs[role]["policy"]
        need(digest(raw) == policy_pins[role], "APPLICATION_POLICY_DRIFT")
        require_builder_separation(cache, namespace, parse(raw))


def review(*, source_inputs, origin_raw, proof_raw, policy_pins, proofs, cache=None, owner=None,
           owner_inputs=None):
    """Always replay original inputs. A successful test pair cannot approve an alternative."""
    original = source_inputs["intake_inputs"]
    resolution = source.prepare(**source_inputs)
    need(digest(resolution) == RESOLUTION, "APPLICATION_RESOLUTION_CHANGED")
    decision = parse(resolution)
    need(decision["alternative_approval_count"] == 0 and decision["release"] == "HOLD"
         and decision["historical_origin_review_sha256"] == intake.ORIGIN, "APPLICATION_DISPOSITION")
    historical = _publisher(original["wheels"], proof_raw, origin_raw)
    selection = dict(selection_raw=original["selection_raw"], selection_sha256=intake.SELECTION,
                     wheels=original["wheels"], lock=original["lock"])
    materials, producer = application.review_with_producer(
        **selection, application_repo=original["application_repo"], companion_repo=original["companion_repo"],
        reference_wheels=original["reference_wheels"], tool_wheels=original["tool_wheels"])
    need(materials == source_inputs["materials"] and digest(materials) == intake.MATERIALS,
         "APPLICATION_REPLAY_CHANGED")
    paired = builds.review(**selection, materials=materials, materials_sha256=intake.MATERIALS, producer=producer,
                           policy_pins=policy_pins, proofs=proofs)
    report = parse(paired)
    checked = report["both_signatures_verified"]
    authenticated = {}
    namespace = None
    if checked:
        # Use the same application policy, attestation and refreshed cache for
        # both candidate owner commitments and the companion separation check.
        from tools import application_owner_approval as approval
        need(type(owner) is approval.OwnerSelection and cache is not None
             and type(owner_inputs) is dict and set(owner_inputs) == {"decision_raw", "metadata_files", "bootstrap"}
             and owner.builder_policy_sha256 == policy_pins["application"], "APPLICATION_OWNER_SELECTION")
        proof = proofs["application"]
        result = approval.verify(owner, source_inputs=source_inputs, policy_raw=proof["policy"],
                                 attestation_raw=proof["attestation"], cache_dir=cache, **owner_inputs)
        namespace = owner.namespace
        check_roles(policy_pins, proofs, cache=cache, namespace=namespace)
        authenticated["candidate_owner_review"] = parse(result)
    else:
        need(cache is None and owner is None and owner_inputs is None, "APPLICATION_INCOMPLETE_ROLE_CHECK")
    return encode(dict(**authenticated, schema_version=FORMAT, registry_review_sha256=decision["registry_review_sha256"],
                       resolution_sha256=digest(resolution), payload_review_sha256=digest(materials),
                       provenance_sha256=digest(paired), material_pins=report["material_pins"],
                       core_inventory_sha256=report["core_inventory_sha256"], lock_sha256=decision["lock_sha256"],
                       historical_origin_review_sha256=digest(origin_raw), historical_publisher=historical,
                       source_matched_count=decision["matched_external_payloads"], alternative_approval_count=0,
                       held_document_count=len(decision["held_documents"]), held_documents_approved=False,
                       both_signatures_verified=checked, role_key_separation_checked=checked,
                       role_check_namespace=namespace, namespace_delegation_approved=False,
                       operational_builders_approved=False, dependency_publishers_verified=False,
                       remaining_release_blockers=decision["remaining_release_blockers"],
                       release="HOLD", publication_committed=False, registry_admitted=False,
                       installable_by_manager=False, grants_authority=False))
