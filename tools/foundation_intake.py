"""Offline intake of C.1 Foundation build evidence. Never opens a ledger for writing."""
import argparse
from itertools import islice
import os
from pathlib import Path
import stat
import sys

from packaging.version import Version

from catalog_contract import need
import dependency_origin as origin
import native_wheel
import producer_build as build
from proposal import MAX_ARTIFACT, MAX_METADATA, MAX_TOTAL, digest, encode_proposal as encode, parse
from tools.producer_release import ProducerTarget, _verify_set
from tools.target_review import TargetReview
from tools.provenance_ledger_authority import require_builder_separation
from wheel_inspection import read_archive, read_headers

# Owner review pins. A C.1 report never selects its repository, target or trust roots.
SOURCE = {"repository_uri": "https://github.com/OpenRGD/rgd-cognition",
          "git_commit": "c0a1f4aea9db3a890079e2c3b3014c50870d33ad"}
TREE = "f2447527452fb8e441817d56e071e44e9e2cfea0"
PYTHON = "3.10.22"
ROOT = "rgd_cognition-0.1.0a1-py3-none-any.whl"
LOCK = "sha256:3980049dc0024fcb32edfc1fa4674e04b1181002e4dc744d3c2cb95da326a67f"
EVIDENCE = "sha256:31ee507de70c5347ffe1874e64e626c785ffff4759bb0152c3755969b93a1747"
TOOLS = {"setuptools-80.9.0-py3-none-any.whl": "062d34222ad13e0cc312a4c02d73f059e86a4acbfbdea8f8f76b28c99f306922",
         "wheel-0.45.1-py3-none-any.whl": "708e7481cc80179af0e556bbf0cc00b8444c7321e2700b8d8580231d13017248"}
FILES = {"source-commit.txt", "source-tree.txt", "build-wheel-sha256.txt",
         "requirements.lock", "wheel-inventory.json"}


def _names(path, limit):
    need(stat.S_ISDIR(path.lstat().st_mode), "C1_DIRECTORY")
    with os.scandir(path) as entries:
        names = {p.name for p in islice(entries, limit + 1)}
    need(len(names) <= limit, "C1_FILE_COUNT")
    return names


def _read(path, limit=MAX_METADATA):
    # Caller supplies a trusted, quiescent staging directory. Never extract here.
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= limit, "C1_FILE")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    need(info.st_size == len(raw), "C1_FILE_SIZE")
    return raw


def _inventory(raw, evidence, payloads):
    doc = parse(raw)
    need(type(doc) is dict and set(doc) == {"target", "python", "implementation", "platform",
         "architecture", "libc", "admission", "core_source_commit", "core_source_root", "wheels"}
         and doc["admission"] == "CANDIDATE_ONLY" and doc["target"] == "foundation"
         and doc["core_source_commit"] is None and doc["core_source_root"] is None
         and doc["implementation"] == "CPython" and doc["architecture"] == "x86_64"
         and doc["python"] == PYTHON and type(doc["platform"]) is str
         and doc["platform"].startswith("Linux-") and type(doc["libc"]) is list
         and len(doc["libc"]) == 2 and doc["libc"][0] == "glibc" and type(doc["libc"][1]) is str
         and Version(doc["libc"][1]) >= Version(evidence["target"]["glibc_floor"]),
         "C1_TARGET")
    expected = []
    for item in sorted([evidence["root"], *evidence["dependencies"]], key=lambda r: r["name"]):
        name = item["filename"]
        payload = payloads[name]
        dist = name.rsplit("-", 3)[0] + ".dist-info"
        archive = (native_wheel.read_native(payload, dist, evidence["target"]["soabi"])[0]
                   if item["native"] else read_archive(payload))
        headers = read_headers(archive[dist + "/METADATA"])
        py, abi, platform = name[:-4].rsplit("-", 3)[1:]
        expected.append(dict(name=item["name"], version=item["version"], filename=name,
                             bytes=item["size_bytes"], sha256=item["sha256"][7:], python_tag=py,
                             abi_tag=abi, platform_tag=platform, requires_python=item["requires_python"],
                             requires_dist=list(map(str, headers.get_all("Requires-Dist", [])))))
    need(encode(doc["wheels"]) == encode(expected), "C1_WHEEL_INVENTORY")


def _inputs(report, repo, reference, tools):
    names = _names(report, 8)
    required = FILES | {"wheelhouse"}
    # Installation receipts belong to Cognition. They cannot confer build authority.
    need(required <= names <= required | {"installed-distributions.json", "local-status.json"},
         "C1_BUNDLE")
    files = {name: _read(report / name) for name in FILES}
    need(files["source-commit.txt"] == (SOURCE["git_commit"] + "\n").encode()
         and files["source-tree.txt"] == (TREE + "\n").encode(), "C1_SOURCE")
    need(digest(files["requirements.lock"]) == LOCK, "C1_LOCK")
    expected = "".join(f"{sha}  {name}\n" for name, sha in sorted(TOOLS.items())).encode()
    need(files["build-wheel-sha256.txt"] == expected and _names(tools, 2) == TOOLS.keys(),
         "C1_BUILD_TOOLS")
    archives = {name: _read(tools / name, MAX_TOTAL) for name in TOOLS}
    need(all(digest(raw)[7:] == TOOLS[name] for name, raw in archives.items()), "C1_TOOL_BYTES")
    house = report / "wheelhouse"
    names = _names(house, 7)
    need(ROOT in names and len(names) == 7 and all(n.endswith(".whl") for n in names), "C1_WHEELS")
    wheels, total = {}, 0
    for name in sorted(names):
        raw = _read(house / name, MAX_ARTIFACT)
        total += len(raw)
        need(total <= MAX_TOTAL, "C1_WHEEL_BYTES")
        wheels[name] = raw
    need(reference.name == ROOT, "C1_REFERENCE_NAME")
    return dict(repo=repo, source=SOURCE, filename=ROOT, wheel=wheels.pop(ROOT),
                reference_wheel=_read(reference, MAX_ARTIFACT), python=PYTHON,
                producer_lock=files["requirements.lock"], dependencies=wheels,
                tool_wheels=archives, handoff=encode({k: digest(v) for k, v in files.items()})), files


def checked_inputs(report, repo, reference, tools, proofs):
    """Owner intake before any CLI proposal. Caller must still authenticate the build and proofs."""
    args, files = _inputs(report, repo, reference, tools)
    materials, raw = build.review(**args)
    doc, evidence = parse(materials), parse(raw)
    need(doc["git_tree"] == TREE and digest(raw) == EVIDENCE, "C1_TARGET_EVIDENCE")
    wheels = args["dependencies"]
    _inventory(files["wheel-inventory.json"], evidence, {**wheels, ROOT: args["wheel"]})
    index = Path(origin.__file__).with_name("reviews") / "dependencies.json"
    pins = [r for r in parse(index.read_bytes()) if r["filename"] in wheels]
    need(len(pins) == len(wheels), "C1_PUBLISHER_SET")
    bundles = {k: _read(proofs / (k + ".json")) for k in wheels}
    lock = origin.project_lock(ROOT, args["wheel"], args["producer_lock"])
    target = TargetReview(PYTHON, lock, wheels, raw, evidence["source_license_sha256"])
    candidate = ProducerTarget(target, args["producer_lock"], bundles)
    return args, materials, candidate, pins


def review(report, repo, reference, tools, proofs, *, builder=None):
    """Diagnostic without a builder. Any requested signature check is mandatory.

    builder = (policy bytes, independent policy digest, DSSE bytes,
               protected current TUF cache, owner-selected publisher namespace).
    """
    args, materials, candidate, pins = checked_inputs(report, repo, reference, tools, proofs)
    doc = parse(materials)
    reasons = ["CLI_EXT_MAPPING_REQUIRED", "AUTHENTICATED_RESERVATION_REQUIRED",
               "PRODUCER_RELEASE_APPROVAL_REQUIRED", "REGISTRY_APPROVAL_REQUIRED"]
    signed = None
    if builder is not None:
        policy, pin, envelope, cache, namespace = builder
        signed = build.verify(**args, policy_raw=policy, policy_sha256=pin, attestation_raw=envelope)
        need(signed["materials_sha256"] == digest(materials) and signed["evidence_sha256"] == EVIDENCE,
             "C1_SIGNED_MATERIALS")
        require_builder_separation(cache, namespace, parse(policy))
    else:
        reasons.insert(0, "AUTHENTICATED_BUILDER_REQUIRED")
    # D.4B binds the exact review and every target via its existing base-policy slot.
    # An unsigned review never yields a policy for submission.
    base = digest(encode(signed)) if signed else digest(materials)
    owner = origin.owner_policy(base, [(EVIDENCE, LOCK, pins)])
    _verify_set(args["wheel"], owner, digest(owner), [candidate])
    return dict(schema_version="openrgd.foundation-intake.v0.1-candidate",
                materials=doc, materials_sha256=digest(materials), target_evidence_sha256=EVIDENCE,
                dependency_publishers_verified=True, verified_publishers=len(pins),
                builder_signature_verified=signed is not None, builder_review=signed,
                candidate_policy_sha256=digest(owner) if signed else None,
                producer_admitted=False, publication_committed=False, installable=False,
                grants_authority=False, activation="HOLD", release_admission="HOLD", reasons=reasons)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("report", "repo", "reference", "tools", "proofs"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--builder", nargs=5, metavar=("POLICY", "PIN", "DSSE", "TUF_CACHE", "NAMESPACE"))
    opts = parser.parse_args(argv)
    try:
        builder = None
        if opts.builder:
            policy, pin, envelope, cache, namespace = opts.builder
            builder = _read(Path(policy)), pin, _read(Path(envelope)), Path(cache), namespace
        result = review(opts.report, opts.repo, opts.reference, opts.tools, opts.proofs, builder=builder)
    except Exception:
        print("FOUNDATION_INTAKE_REJECTED", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(encode(result))
    return 3  # Valid evidence, release on HOLD.


if __name__ == "__main__":
    raise SystemExit(main())
