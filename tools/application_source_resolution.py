"""Registry-only alternative dependency trust preparation.

The existing 4K intake and Core source review are replayed from original
inputs. The result is a non-authorizing proposal for an independent owner,
not a new publication writer, trust root or accepted release-policy format.
"""
import application_source_trust as source
from packaging.utils import parse_wheel_filename
from proposal import digest, encode_proposal as encode, parse
from provenance import need
from tools import application_intake as intake

SOURCE_SELECTION="sha256:edec3b7661bf58c9b7e509bd193cda4289ac816cf68430e7f89777bbda8c19d9"
SOURCE_REVIEW="sha256:a3098f2fbab255da7db930d6c365445a66e2bb40cb788cca4d4aa8a933e17690"
REGISTRY_REVIEW="sha256:c361ad754e8d71406612d13d34bd8f419aeef525119129d4e3e4006208730bcf"


def prepare(*, source_selection_raw, repositories, index_observations, materials, intake_inputs):
    """Prepare exact source-reviewed dependency disposition for owner review."""
    technical = intake.review(**intake_inputs)
    need(digest(technical)==REGISTRY_REVIEW, "APPLICATION_TECHNICAL_REVIEW_PIN")
    report = parse(technical)
    replayed = source.review(source_selection_raw=source_selection_raw,
        source_selection_sha256=SOURCE_SELECTION, repositories=repositories,
        index_observations=index_observations, materials=materials,
        materials_sha256=intake.MATERIALS, selection_raw=intake_inputs["selection_raw"],
        selection_sha256=intake.SELECTION, lock=intake_inputs["lock"], wheels=intake_inputs["wheels"])
    need(digest(replayed)==SOURCE_REVIEW, "APPLICATION_SOURCE_REVIEW_PIN")
    checked = parse(replayed)
    names = {parse_wheel_filename(r["filename"])[0] for r in checked["rows"]}
    need(names==set(report["missing_external_publisher_reviews"]), "APPLICATION_SOURCE_COVERAGE")
    decisions=[]
    for row in checked["rows"]:
        need(row["payload_source_matched"] and row["index"]["index_wheel_matched"]
             and not any("state" in notice for notice in row["notices"])
             and row["publisher_verified"] is False
             and row["alternative_owner_approval"] is False, "APPLICATION_SOURCE_UNRESOLVED")
        decisions.append(dict(filename=row["filename"], wheel_sha256=row["wheel_sha256"],
            source_repository=row["repository"], source_repository_id=row["repository_id"],
            source_tag=row["tag"], source_commit=row["commit"],
            member_inventory_sha256=row["source_member_inventory_sha256"],
            generated_metadata_sha256=row["generated_metadata_sha256"],
            index_observation_sha256=row["index"]["observation_sha256"],
            compared_count=row["compared_count"],
            proposed_method="EXACT_GIT_PAYLOAD_AND_INDEX_CORRESPONDENCE",
            decision="OWNER_APPROVAL_REQUIRED", publisher_verified=False,
            original_build_verified=False))
    held=[]
    for filename, members in sorted(checked["held_documents"].items()):
        row=next((x for x in checked["rows"] if x["filename"]==filename),None)
        need(row is not None and row["payload_source_matched"], "APPLICATION_HELD_SOURCE")
        for path, sha in sorted(members.items()):
            held.append(dict(filename=filename, path=path, sha256=sha,
                source_bytes_matched=True, proposed_disposition="RETAIN_OPAQUE_DATA_ONLY",
                decision="OWNER_APPROVAL_REQUIRED"))
    # The current release/installation decisions are untouched. This exact
    # proposal can be reviewed as an input to a future shared signed policy.
    return encode(dict(schema_version="openrgd.registry-application-source-resolution.v0.1-candidate",
        registry_review_sha256=REGISTRY_REVIEW, materials_sha256=intake.MATERIALS,
        source_selection_sha256=SOURCE_SELECTION, source_review_sha256=SOURCE_REVIEW,
        lock_sha256=report["lock_sha256"], dependencies=decisions, held_documents=held,
        historical_origin_review_sha256=report["historical_origin_review_sha256"],
        matched_external_payloads=len(decisions), alternative_approval_count=0,
        remaining_release_blockers=report["release_blockers"]+[
            "ALTERNATIVE_DEPENDENCY_TRUST_APPROVAL_REQUIRED"],
        dependency_publishers_verified=False, dependency_build_provenance_verified=False,
        release="HOLD", registry_admitted=False, publication_committed=False,
        installable_by_manager=False, grants_authority=False))
