"""Registry-only technical review of application evidence. No reservation or publication."""
import application_admission as core
from proposal import MAX_METADATA, digest, encode_proposal as encode, parse
from provenance import need
from wheel_inspection import read_headers, field

# Reviewer selection. Never copied out of a submission.
SELECTION = "sha256:fd087ff8f80a702ec84f259ebc8846a37b368f8cfea1040daf205c8410d2761f"
MATERIALS = "sha256:88deadd17d1d6ccdc317f9187773d321f0faf8c66e4bf2db48433978112918b1"
EVIDENCE = "sha256:841b7d77cd87ff2d2b6de38371582f91ae2433ae4e6288e8048317c3be95509b"
INVENTORY = "sha256:1ff98219182399bf23931965c19cb698ec3a79b0680e2481e109bf1a162d9fab"
FORMAT = "openrgd.registry-application-review.v0.1-candidate"


def _producer(materials, archives):
    graph = materials["dependencies"]
    rows = []
    for item in sorted(graph["packages"], key=lambda row: row["filename"]):
        name = item["filename"]
        metadata, = (data for path, data in archives[name].items() if path.endswith(".dist-info/METADATA"))
        headers = read_headers(metadata)
        rows.append(dict(filename=name, name=field(headers, "Name"), version=field(headers, "Version"),
                         sha256=item["sha256"], size_bytes=item["size_bytes"],
                         requires_dist=list(map(str, headers.get_all("Requires-Dist", [])))))
    return dict(scope="TWO_ROOT_OFFLINE_EDITOR_CANDIDATE", target=graph["target"], roots=graph["roots"],
                profile_source_commit=materials["application"]["source"]["git_commit"],
                core_source_commit=materials["companion"]["source"]["git_commit"],
                constraint_source_commit="ff4e8790fa8c5fe076366cd5491b87a78fef1bc5",
                shared_review_commit="567eef5ef020f9d1d57f606d3207a85fde8a3539",
                lock_sha256=graph["lock_sha256"], outside_current_target_limits=graph["large_pure"],
                wheels=rows, package_provenance_verified=False, registry_admitted=False,
                installable_by_manager=False, grants_authority=False)


def review(*, evidence, selection_raw, application_repo, companion_repo,
           reference_wheels, tool_wheels, wheels, lock):
    """Observe the exact Profile #8 submission against independent sources and tool bytes."""
    need(type(evidence) is bytes and len(evidence) <= MAX_METADATA and digest(evidence) == EVIDENCE,
         "APPLICATION_EVIDENCE_PIN")
    inputs = dict(selection_raw=selection_raw, selection_sha256=SELECTION, wheels=wheels, lock=lock)
    report = core.review(**inputs, application_repo=application_repo, companion_repo=companion_repo,
                         reference_wheels=reference_wheels, tool_wheels=tool_wheels)
    doc, archives = core.replay(**inputs, materials=report, materials_sha256=MATERIALS)
    need(doc["companion"]["source_inventory_sha256"] == INVENTORY, "APPLICATION_CORE_INVENTORY")
    need(encode(_producer(doc, archives)) == encode(parse(evidence)), "APPLICATION_PRODUCER_CLAIMS")
    blockers = doc["release_blockers"] + [
        "NAMESPACE_UNCONFIRMED", "ROOT_PROVENANCE_REQUIRED", "DEPENDENCY_PROVENANCE_REQUIRED",
        "TRUSTED_COMPANION_RECEIPT_REQUIRED", "PUBLICATION_APPROVAL_REQUIRED"]
    return encode(dict(schema_version=FORMAT, selection_sha256=SELECTION, materials_sha256=MATERIALS,
                       producer_evidence_sha256=EVIDENCE, core_inventory_sha256=INVENTORY,
                       lock_sha256=doc["dependencies"]["lock_sha256"], technical_review="PASS",
                       release="HOLD", release_blockers=blockers, registry_admitted=False,
                       publication_committed=False, installable_by_manager=False, grants_authority=False))
