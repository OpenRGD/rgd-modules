"""Registry-only technical review of application evidence. No reservation or publication."""
import application_admission as core
from proposal import MAX_METADATA, digest, encode_proposal as encode, parse
from provenance import need
from wheel_inspection import read_headers, field

# Reviewer selection. Never copied out of a submission.
SELECTION = "sha256:5fae1ea624a722dfdf47f369ba96a090fdc670e6b2610d843ee4f115b924efb0"
MATERIALS = "sha256:1a8c279230a09ae1bcddc038bc7adec41a17ee6ab3a4b3e2671cf6d5157be2e7"
EVIDENCE = "sha256:eb32dea851b37dc4d362e6c32ec98ccabf9cff0b85da99e4f21225041162e68e"
INVENTORY = "sha256:1ff98219182399bf23931965c19cb698ec3a79b0680e2481e109bf1a162d9fab"
PRODUCER = "sha256:013edaeec8f22325111d276ca10a5d0f68d80c349177721f0da2ac22e74a8215"
# Exact scope of the historical Core #106 origin review. No publisher selection for a new build.
ORIGIN = "sha256:7c746f6eae425a5c7f52f1252c731140e040f2ab5bd7f2aae47ffba39f1a3a5b"
ORIGIN_WHEEL = "sha256:571ac1dc6991c450b25a9c2d84a3705e2ae7a53467b5d111c24fa8baabbed320"
FORMAT = "openrgd.registry-application-review.v0.2-candidate"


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
    return dict(scope="SINGLE_DECLARED_ROOT_OFFLINE_EDITOR_CANDIDATE", target=graph["target"], roots=graph["roots"],
                profile_source_commit=materials["application"]["source"]["git_commit"],
                core_source_commit=materials["companion"]["source"]["git_commit"],
                constraint_source_commit="ff4e8790fa8c5fe076366cd5491b87a78fef1bc5",
                shared_review_commit="567eef5ef020f9d1d57f606d3207a85fde8a3539",
                lock_sha256=graph["lock_sha256"], outside_current_target_limits=graph["large_pure"],
                wheels=rows, package_provenance_verified=False, registry_admitted=False,
                installable_by_manager=False, grants_authority=False)


def review(*, evidence, producer, selection_raw, application_repo, companion_repo,
           reference_wheels, tool_wheels, wheels, lock):
    """Observe the exact Profile #9 submission against independent sources and tool bytes."""
    need(type(evidence) is bytes and len(evidence) <= MAX_METADATA and digest(evidence) == EVIDENCE,
         "APPLICATION_EVIDENCE_PIN")
    need(type(producer) is bytes and len(producer) <= MAX_METADATA and digest(producer) == PRODUCER,
         "APPLICATION_PRODUCER_PIN")
    inputs = dict(selection_raw=selection_raw, selection_sha256=SELECTION, wheels=wheels, lock=lock)
    report = core.review(**inputs, application_repo=application_repo, companion_repo=companion_repo,
                         reference_wheels=reference_wheels, tool_wheels=tool_wheels)
    doc, archives = core.replay(**inputs, materials=report, materials_sha256=MATERIALS)
    need(doc["companion"]["source_inventory_sha256"] == INVENTORY, "APPLICATION_CORE_INVENTORY")
    need(encode(_producer(doc, archives)) == encode(parse(evidence)), "APPLICATION_PRODUCER_CLAIMS")
    candidate = parse(producer)
    app = doc["application"]
    members = archives[candidate["artifact"]["filename"]]
    need(candidate["source_commit"] == app["source"]["git_commit"] and candidate["source_tree"] == app["git_tree"]
         and candidate["source_license_sha256"] == app["license_sha256"] and candidate["license_expression"] == "MIT"
         and candidate["build_tools"] == doc["tools"]
         and candidate["artifact"]["sha256"] == digest(wheels[candidate["artifact"]["filename"]])
         and candidate["wheel_members"] == [dict(path=p, sha256=digest(data), size_bytes=len(data))
                                            for p, data in sorted(members.items())], "APPLICATION_PRODUCER_SOURCE")
    packages = {p["name"]: p for p in doc["dependencies"]["packages"]}
    need(packages["rgd-profile"]["active"] == [candidate["declared_core_requirement"]]
         and packages["annotated-doc"]["sha256"] == ORIGIN_WHEEL, "APPLICATION_DEPENDENCY_BINDING")
    missing = sorted(packages.keys() - {"rgd-profile", "rgd", "annotated-doc"})
    blockers = doc["release_blockers"] + [
        "NAMESPACE_UNCONFIRMED", "PRODUCER_DESIGNATION_REQUIRED", "ROOT_PROVENANCE_REQUIRED",
        "DEPENDENCY_PROVENANCE_REQUIRED", "INCOMPLETE_PUBLISHER_COVERAGE",
        "TRUSTED_COMPANION_RECEIPT_REQUIRED", "PUBLICATION_APPROVAL_REQUIRED"]
    return encode(dict(schema_version=FORMAT, selection_sha256=SELECTION, materials_sha256=MATERIALS,
                       producer_evidence_sha256=PRODUCER, closure_evidence_sha256=EVIDENCE,
                       producer_materials_sha256=doc["producer_materials_sha256"],
                       historical_origin_review_sha256=ORIGIN, missing_external_publisher_reviews=missing,
                       dependency_publishers_verified=False, dependency_build_provenance_verified=False,
                       core_inventory_sha256=INVENTORY,
                       lock_sha256=doc["dependencies"]["lock_sha256"], technical_review="PASS",
                       release="HOLD", release_blockers=blockers, registry_admitted=False,
                       publication_committed=False, installable_by_manager=False, grants_authority=False))
