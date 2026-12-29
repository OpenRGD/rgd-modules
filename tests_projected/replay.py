"""Registry admission tests. All trust, control, and ledger state is temporary."""
from dataclasses import replace
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.check_projected_source import CORE, trusted_checkout, use_core

if __name__ != "__main__" or len(sys.argv) != 3:
    raise SystemExit("Run directly with Python -IB or -IBO and the directory of clean pinned upstreams and the tool wheel directory")
TOOLS = Path(sys.argv[2]).resolve(strict=True)
UPSTREAM = Path(sys.argv[1]).resolve(strict=True)
CORE_DIR = (UPSTREAM / "core").resolve(strict=True)
CONTRACTS = CORE_DIR / "contracts"
use_core(CORE_DIR)
PINS = {
    "manager": "81839a48a9943288db1c515ff9301867b09fda79",
    "visual": "b359add664a00ab738d571015a07066964ea30f0",
    "periph": "7741790b65da1ebbd3ee1127162ab98bc89e4300",
}
for name, pin in PINS.items():
    trusted_checkout((UPSTREAM / name).resolve(strict=True), pin)
sys.path.extend(str(ROOT / family) for family in ("tests_trust", "tests_ledger", "tests_admission"))
sys.path.append(str(UPSTREAM / "manager/src"))
sys.path.extend(str(CONTRACTS / name / "v0.1.0") for name in (
    "release-admission", "module-planning", "manager-service"))

import author
import projected_build as pb
import projected_fixture as builder
from admission import project_admission
from ledger_contract import make_receipt
import passive
import projection as historical
import reconcile as rc
import planning_fixture as pf
from planning_contract import PlanningError
from catalog_contract import AdmissionError
from proposal import digest, encode_proposal as encode, parse
from provenance import source_inventory, ProvenanceError
from provenance_fixture import build_source_fixture, verification_inputs
from rgd_module_manager import operation_contract
from rgd_module_manager.legacy import LegacyReader, ManagerError
from rgd_module_manager.planning import PlanningSession, open_planning_session
from rgd_module_manager.preview import refresh_preview
from rgd_registry import core as legacy
from test_catalog_preview import preview_metadata
from test_release_ledger import CAT, control, fixture_policy, reserve_request
from test_trusted_review import CatalogFixture, NAMESPACE
from tools.project_catalog import project_catalog
from tools.projected_reservation import reserve_projected
from tools.projected_review import Selection, Submission, IntakeError, admit_for_review, review_source
from tools.provenance_ledger_authority import provenance_reservation_authorizer
from tools.release_ledger import CandidateLedger, LedgerError
from tools.review_trusted_candidate import BASE, MemoryMetadata
from tools.tuf_ledger_authority import tuf_reservation_authorizer
from wheel_inspection import read_archive

# Use Core's fixed fixture builder only in this offline harness. It accepts
# no external project. The tool being tested never runs a build backend.
harness = runpy.run_path(str(CONTRACTS / "source-projection/v0.2.0/conformance.py"))
build, git, commit = (harness[key] for key in ("build", "git", "commit"))
pack = runpy.run_path(str(CONTRACTS / "publication-trust/v0.1.0/conformance.py"))["pack"]
MODULE = "org.example.word-count"
VERSION = "0.1.0"
BUILD_PATH = f"build-reviews/{MODULE}/{VERSION}.json"
TARGET = f"projections/{MODULE}/{VERSION}.json"


def source_pair(repo):
    files = passive.starter(MODULE)
    files["module.py"] = b'raise RuntimeError("provider ran")\n' + files["module.py"]
    author.write_new(repo, files)
    git(repo, "init", "--object-format=sha1", "-q")
    claim = commit(repo)
    projection, stage = rc.project(repo, claim)
    return claim, projection, stage


def producer_inputs(claim, stage, filename, wheel):
    # Derive independently on the producer side, without an intake report.
    prefix = "rgd_org_example_word_count/"
    return dict(manifest_raw=stage[prefix + passive.MANIFEST],
                descriptor_bytes={k[len(prefix):]: v for k, v in stage.items()
                                  if k.startswith(prefix) and k.endswith(".json")
                                  and k != prefix + passive.MANIFEST},
                artifact_bytes={"wheel": wheel}, source_claim=encode(claim), filename=filename)


class ProjectedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        claim, raw, stage = source_pair(cls.root / "author")
        filename, wheel = build(raw, stage)
        cls.submission = Submission(raw, filename, wheel)
        cls.inputs = producer_inputs(claim, stage, filename, wheel)
        # Separate store, no shared Git objects, generated tree, or wheel.
        repo = cls.root / "reviewer"
        trusted, projection, files = source_pair(repo)
        name, rebuilt = build(projection, files)
        cls.owner = Selection(repo, trusted["repository_uri"], trusted["git_commit"],
                              MODULE, VERSION, passive.RECIPE, digest(projection), name, rebuilt)
        # Local working edits must have no influence on a review of the commit.
        (repo / "module.py").write_text("raise RuntimeError('worktree')", encoding="utf-8")
        print("CUSTOM", trusted["git_commit"], digest(projection), len(rebuilt), digest(rebuilt), flush=True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.cache = self.work / "private"
        self.cache.mkdir()
        self.catalog = CatalogFixture()
        self.ledger = CandidateLedger.initialize(self.work / "ledger.sqlite", CAT, str(uuid4()))
        self.start = self.ledger.checkpoint()
        self.bundle = self.signed()

    def signed(self, *, extra=None, **options):
        if extra is None:
            extra = {TARGET: self.submission.projection_raw}
        return self.catalog.bundle(self.inputs, extra_targets=extra, **options)

    def intake(self, bundle=None, *, first=True, **changes):
        bundle = self.bundle if bundle is None else bundle
        args = dict(owner=self.owner, submission=self.submission, namespace=NAMESPACE,
                    cache_dir=self.cache, bootstrap=self.catalog.bootstrap if first else None,
                    timestamp_sha256=digest(bundle["metadata_files"]["timestamp.json"]),
                    ledger=self.ledger, checkpoint_raw=self.start, **bundle)
        args.update(changes)
        return admit_for_review(**args)

    def test_signed_review_does_not_publish_install_build_or_execute(self):
        before = (legacy.REGISTRY_ROOT / "index.json").read_bytes()
        original = subprocess.run

        def git_read_only(cmd, **kwargs):
            self.assertEqual(cmd[:3], ["git", "--no-replace-objects", "-C"])
            self.assertIn(cmd[4], ("ls-tree", "cat-file"))
            return original(cmd, **kwargs)

        with patch.object(socket, "socket", side_effect=AssertionError("network")), \
             patch.object(legacy, "install", side_effect=AssertionError("installation")), \
             patch.object(CandidateLedger, "apply", side_effect=AssertionError("ledger write")), \
             patch.object(subprocess, "run", side_effect=git_read_only):
            source = review_source(self.owner, self.submission)
            result = self.intake()
            self.assertEqual(result, self.intake(first=False))
        self.assertEqual(source["status"], "SOURCE_MATCH_ONLY")
        self.assertFalse(source["publisher_delegation_verified"])
        self.assertEqual(encode(source["proposal"]), self.bundle["submitted_proposal_raw"])
        self.assertEqual(result["status"], "ADMITTED_FOR_REVIEW_ONLY")
        self.assertEqual(result["projection_target"], TARGET)
        self.assertEqual((result["selected_inputs"], result["generated_outputs"]), (2, 6))
        self.assertEqual(result["inspection_sha256"], parse(self.bundle["review_raw"])["inspection_sha256"])
        self.assertEqual(result["ledger_checkpoint_sha256"], digest(self.start))
        for key in ("projection_target_verified", "publisher_delegation_verified",
                    "registry_review_target_verified", "reference_bytes_matched"):
            self.assertIs(result[key], True)
        for key in ("publication_committed", "release_admitted", "build_provenance_verified",
                    "dependency_resolution_verified", "host_compatibility_verified",
                    "installable", "grants_authority"):
            self.assertIs(result[key], False)
        self.assertEqual(self.ledger.checkpoint(), self.start)
        self.assertEqual(before, (legacy.REGISTRY_ROOT / "index.json").read_bytes())
        self.assertNotIn("rgd_org_example_word_count", sys.modules)

    def test_manager_has_no_discovery_or_plan_from_review(self):
        report = self.intake()
        prefix = self.work / "prefix"
        prefix.mkdir()
        reader = LegacyReader(prefix)
        with self.assertRaisesRegex(ManagerError, "LEGACY_RELEASE_NOT_FOUND"):
            reader.status(MODULE, VERSION)
        with self.assertRaises(operation_contract.Rejected):
            operation_contract.check("Plan", report)
        self.assertEqual(list(prefix.iterdir()), [])

    def test_independent_selection(self):
        for change in (dict(repository_uri="https://example.invalid/another"),
                       dict(git_commit="0" * 40), dict(store=self.work / "missing"),
                       dict(module_id="org.example.other"), dict(module_version="0.2.0"),
                       dict(recipe=rc.VISUAL), dict(recipe="service"),
                       dict(projection_sha256=digest(b"different")), dict(rebuilt_wheel=b""),
                       dict(rebuilt_filename="another.whl"), dict(rebuilt_wheel=b"different")):
            with self.subTest(field=next(iter(change))), self.assertRaises(IntakeError):
                self.intake(owner=replace(self.owner, **change))
        self.assertFalse(any(self.cache.iterdir()))

    def test_same_wheel_changed_commit(self):
        repo = self.work / "another"
        source_pair(repo)
        (repo / "note").write_bytes(b"unselected")
        git(repo, "add", "note")
        claim = commit(repo)
        raw, files = rc.project(repo, claim)
        self.assertNotEqual(digest(raw), self.owner.projection_sha256)
        self.assertEqual(build(raw, files), (self.submission.filename, self.submission.wheel))
        submission = replace(self.submission, projection_raw=raw)
        owner = replace(self.owner, store=repo, projection_sha256=digest(raw))
        with self.assertRaisesRegex(IntakeError, "PROJECTED_SOURCE_REJECTED"):
            self.intake(owner=owner, submission=submission)
        with self.assertRaisesRegex(IntakeError, "SUBMITTED_PROPOSAL_MISMATCH"):
            self.intake(owner=replace(owner, git_commit=claim["git_commit"]), submission=submission)

    def test_projection_is_regenerated_even_if_digest_is_replaced(self):
        for field in ("git_tree", "inputs", "generators", "build", "entry_point", "installable"):
            data = parse(self.submission.projection_raw)
            data[field] = {"git_tree": "0"*40, "inputs": [], "generators": [],
                           "build": {}, "entry_point": {}, "installable": True}[field]
            raw = encode(data)
            with self.subTest(field=field), self.assertRaisesRegex(IntakeError, "PROJECTED_SOURCE_REJECTED"):
                self.intake(owner=replace(self.owner, projection_sha256=digest(raw)),
                            submission=replace(self.submission, projection_raw=raw))
        self.assertFalse(any(self.cache.iterdir()))

    def test_recomputed_record_and_metadata_only_difference(self):
        files = read_archive(self.submission.wheel)
        record = next(k for k in files if k.endswith("/RECORD"))
        meta = next(k for k in files if k.endswith("/METADATA"))
        altered = pack({**files, meta: b"Summary: changed\n" + files[meta]}, record, recompute=True)
        s = replace(self.submission, wheel=altered)
        # This archive passes the selected-file check. Full equality is stronger.
        rc.review(self.owner.store, parse(self.inputs["source_claim"]), self.owner.recipe,
                  self.owner.projection_sha256, s.projection_raw, s.filename, s.wheel)
        with self.assertRaisesRegex(IntakeError, "INDEPENDENT_WHEEL_MISMATCH"):
            self.intake(submission=s)
        for path, data in (("rgd_org_example_word_count/module.py", b"# changed\n"),
                           ("rgd_org_example_word_count/new.py", b"# extra\n"),
                           (meta, b"Requires-Dist: extra\n" + files[meta])):
            changed = pack({**files, path: data}, record, recompute=True)
            with self.subTest(path=path), self.assertRaisesRegex(IntakeError, "PROJECTED_SOURCE_REJECTED"):
                self.intake(owner=replace(self.owner, rebuilt_wheel=changed),
                            submission=replace(s, wheel=changed))

    def test_bad_publisher_or_review_and_role_separation(self):
        for option in ("bad_publisher_signature", "bad_registry_signature", "shared_key",
                       "wrong_scope", "overlap", "bypass", "wrong_report", "expired"):
            with self.subTest(option=option):
                private = self.work / option
                private.mkdir()
                with self.assertRaisesRegex(IntakeError, "AUTHENTICATED_REVIEW_REJECTED"):
                    self.intake(self.signed(**{option: True}), cache_dir=private)
        self.assertEqual(self.ledger.checkpoint(), self.start)

    def test_review_alone_cannot_authenticate_a_projection(self):
        for i, extra in enumerate(({}, {TARGET: self.submission.projection_raw + b" "},
                                   {TARGET.replace(MODULE, "org.example.other"): self.submission.projection_raw})):
            private = self.work / str(i)
            private.mkdir()
            with self.subTest(case=i), self.assertRaisesRegex(IntakeError, "AUTHENTICATED_REVIEW_REJECTED"):
                self.intake(self.signed(extra=extra), cache_dir=private)
        self.assertEqual(self.ledger.checkpoint(), self.start)

    def test_no_proposal_reencoding_or_unpinned_timestamp(self):
        with self.assertRaisesRegex(IntakeError, "SUBMITTED_PROPOSAL_MISMATCH"):
            self.intake(submitted_proposal_raw=self.bundle["submitted_proposal_raw"] + b" ")
        with self.assertRaisesRegex(IntakeError, "TIMESTAMP_PIN_MISMATCH"):
            self.intake(timestamp_sha256=digest(b"other timestamp"))
        self.assertFalse(any(self.cache.iterdir()))

    def test_withdrawal_old_view_and_bootstrap_reset_are_denied(self):
        self.intake()
        with self.assertRaisesRegex(IntakeError, "AUTHENTICATED_REVIEW_REJECTED") as stopped:
            self.intake(self.signed(version=2, withdraw=True), first=False)
        self.assertEqual(str(stopped.exception.__cause__), "REGISTRY_REVIEW_WITHDRAWN")
        with self.assertRaisesRegex(IntakeError, "AUTHENTICATED_REVIEW_REJECTED"):
            self.intake(first=False)
        with self.assertRaisesRegex(IntakeError, "AUTHENTICATED_REVIEW_REJECTED"):
            self.intake()
        self.assertEqual(self.ledger.checkpoint(), self.start)

    def test_no_fallback_after_incomplete_refresh(self):
        self.intake()
        second = self.signed(version=2)
        second["metadata_files"].pop("2.targets.json")
        with self.assertRaisesRegex(IntakeError, "AUTHENTICATED_REVIEW_REJECTED"):
            self.intake(second, first=False)
        self.assertEqual(self.ledger.checkpoint(), self.start)

    def test_ledger_scope_and_exact_checkpoint_required(self):
        other = CandidateLedger.initialize(self.work / "other.sqlite", CAT, str(uuid4()))
        with self.assertRaisesRegex(IntakeError, "LEDGER_VIEW_MISMATCH"):
            self.intake(checkpoint_raw=other.checkpoint())
        with self.assertRaisesRegex(IntakeError, "LEDGER_VIEW_MISMATCH"):
            self.intake(first=False, checkpoint_raw=self.start + b" ")

    def test_ledger_reopen_idempotency_tombstones_and_checkpoint(self):
        # Exercise the historical TUF-only writer in a disposable ledger.
        # The intake itself cannot write. A TUF-only event cannot enter a
        # provenance-reviewed preview. A retry is only a historical receipt.
        proposal = self.bundle["submitted_proposal_raw"]
        review = self.bundle["review_raw"]
        request = reserve_request(self.ledger.ledger_id, proposal, review)
        raw = encode(request)
        writer_cache = self.work / "writer"
        writer_cache.mkdir()
        scope = (self.ledger.path, CAT, self.ledger.ledger_id)
        auth = tuf_reservation_authorizer(
            catalog_id=CAT, ledger_id=self.ledger.ledger_id, **self.inputs, namespace=NAMESPACE,
            metadata_files=self.bundle["metadata_files"], cache_dir=writer_cache,
            bootstrap=self.catalog.bootstrap)
        receipt = CandidateLedger(*scope, authorizer=auth).apply(raw, proposal, review)
        self.assertEqual(receipt["state_after"], "RESERVED_CANDIDATE")
        self.assertFalse(receipt["publication_committed"])
        with self.assertRaisesRegex(AdmissionError, "PROVENANCE_CONTEXT_REQUIRED"):
            project_catalog(self.ledger, {(MODULE, VERSION): self.inputs["manifest_raw"]})
        with self.assertRaisesRegex(IntakeError, "LEDGER_VIEW_MISMATCH"):
            self.intake()
        with self.assertRaisesRegex(IntakeError, "RELEASE_ALREADY_RESERVED"):
            self.intake(first=False, checkpoint_raw=self.ledger.checkpoint())
        for revision, op, reason in ((1, "WITHDRAW", "RELEASE_WITHDRAWN"), (2, "REVOKE", "RELEASE_REVOKED")):
            req, notice = control(request, op, revision)
            CandidateLedger(*scope, authorizer=fixture_policy).apply(encode(req), proposal, notice)
            checkpoint = self.ledger.checkpoint()
            reopened = CandidateLedger(*scope, minimum_checkpoint=checkpoint)
            self.assertEqual(reopened.apply(raw, proposal, review), receipt)
            with self.assertRaisesRegex(IntakeError, reason):
                self.intake(first=False, ledger=reopened, checkpoint_raw=checkpoint)
            self.assertEqual(reopened.checkpoint(), checkpoint)
        self.assertEqual(parse(checkpoint)["event_sequence"], 3)
        with self.assertRaisesRegex(LedgerError, "CHECKPOINT_ROLLBACK"):
            older = dict(parse(checkpoint), event_sequence=4)
            CandidateLedger(*scope, minimum_checkpoint=encode(older))

    def test_reserved_key_with_changed_source_is_a_conflict(self):
        # Same artifact and release key, another source claim and proposal.
        changed = dict(parse(self.inputs["source_claim"]), git_commit="a"*40)
        other = self.catalog.bundle(dict(self.inputs, source_claim=encode(changed)))
        p, r = other["submitted_proposal_raw"], other["review_raw"]
        req = reserve_request(self.ledger.ledger_id, p, r)
        CandidateLedger(self.ledger.path, CAT, self.ledger.ledger_id,
                        authorizer=fixture_policy).apply(encode(req), p, r)
        checkpoint = self.ledger.checkpoint()
        with self.assertRaisesRegex(IntakeError, "RELEASE_KEY_CONTENT_CONFLICT"):
            self.intake(checkpoint_raw=checkpoint)
        self.assertEqual(checkpoint, self.ledger.checkpoint())

    def test_two_files_cannot_claim_whole_tree_provenance(self):
        record = parse(self.submission.projection_raw)
        root = record["package_root"]
        with self.assertRaisesRegex(ProvenanceError, "SOURCE_LAYOUT_UNSUPPORTED"):
            source_inventory(self.owner.store, self.owner.git_commit, root)
        # A genuine fixture signature over the wrong type of materials cannot
        # substitute a projection digest for a whole Git tree commitment.
        fixture = build_source_fixture(self.work / "builder")
        policy = dict(fixture["policy"], module_id=MODULE, module_version=VERSION,
                      package_root=root, **record["source"], source_tree_sha256=digest(self.submission.projection_raw),
                      recipe_sha256=next(r["sha256"] for r in record["generators"]
                                         if r["destination"] == "pyproject.toml"))
        signed = verification_inputs(dict(fixture, policy=policy, inputs=self.inputs,
                                          repository=self.owner.store))
        p = signed.pop("submitted_proposal_raw")
        r = self.bundle["review_raw"]
        req = encode(reserve_request(self.ledger.ledger_id, p, r))
        auth = provenance_reservation_authorizer(
            catalog_id=CAT, ledger_id=self.ledger.ledger_id, namespace=NAMESPACE,
            metadata_files=self.bundle["metadata_files"], cache_dir=self.cache,
            bootstrap=self.catalog.bootstrap, **signed)
        writer = CandidateLedger(self.ledger.path, CAT, self.ledger.ledger_id, authorizer=auth)
        with self.assertRaisesRegex(LedgerError, "BUILD_PROVENANCE_REJECTED") as stopped:
            writer.apply(req, p, r)
        self.assertEqual(str(stopped.exception.__cause__), "SOURCE_LAYOUT_UNSUPPORTED")
        self.assertEqual(self.ledger.checkpoint(), self.start)
        self.assertFalse(any(self.cache.iterdir()))

    def test_positive_whole_tree_control_to_real_manager_preview(self):
        # Unmodified EXT-01B.3D control, separate identity and independent roles.
        # This control uses only the historical whole-tree profile.
        fixture = build_source_fixture(self.work / "whole-tree")
        signed = verification_inputs(fixture)
        bundle = self.catalog.bundle(fixture["inputs"])
        p = signed.pop("submitted_proposal_raw")
        r = bundle["review_raw"]
        req = reserve_request(self.ledger.ledger_id, p, r)
        auth = provenance_reservation_authorizer(
            catalog_id=CAT, ledger_id=self.ledger.ledger_id, namespace=NAMESPACE,
            metadata_files=bundle["metadata_files"], cache_dir=self.cache,
            bootstrap=self.catalog.bootstrap, **signed)
        writer = CandidateLedger(self.ledger.path, CAT, self.ledger.ledger_id, authorizer=auth)
        receipt = writer.apply(encode(req), p, r)
        key = req["module_id"], req["module_version"]
        self.assertNotEqual(key[0], MODULE)
        raw = project_catalog(self.ledger, {key: signed["manifest_raw"]})
        admission = parse(raw)["entries"][0]["admission"]
        self.assertEqual(admission["reservation_receipt_sha256"], digest(encode(receipt)))
        self.assertEqual(admission["attestation_sha256"], digest(signed["attestation_raw"]))
        private = self.work / "manager"
        private.mkdir()
        session = open_planning_session(
            catalog_raw=raw, catalog_id=CAT, ledger_id=self.ledger.ledger_id,
            cache_dir=private, metadata_base_url=BASE,
            fetcher=MemoryMetadata(preview_metadata(self.catalog, raw, 2)),
            bootstrap=self.catalog.bootstrap, prior_raw=None)
        policy = encode(pf.fixture_policy([key, (MODULE, VERSION)], ledger_id=self.ledger.ledger_id))
        args = dict(host_raw=encode(pf.fixture_host()), policy_raw=policy,
                    request_raw=encode(pf.fixture_request([key])))
        lock = parse(session.plan(**args))
        self.assertEqual(lock["releases"][0]["artifact"]["sha256"], digest(signed["artifact_bytes"]["wheel"]))
        for flag in ("installable", "grants_authority", "host_compatibility_verified",
                     "publication_committed", "package_dependencies_resolved"):
            self.assertIs(lock[flag], False)
        with self.assertRaisesRegex(PlanningError, "DEPENDENCY_RELEASE_MISSING"):
            session.plan(**dict(args, request_raw=encode(pf.fixture_request([(MODULE, VERSION)]))))
        with self.assertRaisesRegex(PlanningError, "PLANNING_SHAPE"):
            session.plan(**dict(args, host_raw=encode(pf.fixture_host(supported_wheel_tags=["py2-none-any"]))))
        with self.assertRaisesRegex(PlanningError, "DECLARED_HOST_PROFILE_MISMATCH"):
            session.plan(**dict(args, host_raw=encode(pf.fixture_host(supported_wheel_tags=[]))))

    def test_cli_separate_inputs(self):
        def write(folder, name, data):
            parent = self.work / folder
            parent.mkdir(exist_ok=True)
            out = parent / name
            out.write_bytes(data)
            return out

        wheel = write("author", self.submission.filename, self.submission.wheel)
        rebuilt = write("reviewer", self.owner.rebuilt_filename, self.owner.rebuilt_wheel)
        raw = write("author", "source-projection.json", self.submission.projection_raw)
        cmd = [sys.executable, "-IBO", ROOT / "tools/check_projected_source.py",
               "--core", CORE_DIR, "--store", self.owner.store, "--repository", self.owner.repository_uri,
               "--commit", self.owner.git_commit, "--module", MODULE, "--version", VERSION,
               "--recipe", self.owner.recipe, "--projection-sha256", self.owner.projection_sha256,
               "--projection", raw, "--wheel", wheel, "--rebuilt", rebuilt]
        self.assertEqual(parse(subprocess.check_output(cmd, timeout=30)),
                         review_source(self.owner, self.submission))
        alias = rebuilt.parent / "alias"
        alias.hardlink_to(wheel)
        for wrong in (wheel, alias):
            stopped = subprocess.run(cmd[:-1] + [wrong], capture_output=True, timeout=30)
            self.assertEqual(stopped.returncode, 2)
            self.assertIn(b"independently rebuilt", stopped.stderr)


    def candidate(self, *, role=None, target=True, version=1, **options):
        tools = builder.archives(TOOLS)
        signed = builder.signed(self.submission.projection_raw, self.submission.wheel,
                                tools, self.catalog.keys.get(role))
        report = pb.verify_projected_build(
            local_repository=self.owner.store, projection_raw=self.submission.projection_raw,
            submitted_proposal_raw=self.bundle["submitted_proposal_raw"],
            filename=self.submission.filename, wheel=self.submission.wheel, tool_wheels=tools, **signed)
        targets = {TARGET: self.submission.projection_raw}
        if target:
            targets[BUILD_PATH] = encode(report)
        bundle = self.signed(extra=targets, version=version, **options)
        req = reserve_request(self.ledger.ledger_id, bundle["submitted_proposal_raw"], bundle["review_raw"])
        return dict(owner=self.owner, submission=self.submission, request_raw=encode(req),
                    namespace=NAMESPACE, cache_dir=self.cache, bootstrap=self.catalog.bootstrap,
                    ledger=self.ledger, checkpoint_raw=self.start, tool_wheels=tools,
                    timestamp_sha256=digest(bundle["metadata_files"]["timestamp.json"]), **bundle, **signed)

    def preview(self, raw, version, prior=None, **options):
        private = self.work / "manager"
        private.mkdir(exist_ok=True)
        return refresh_preview(
            catalog_raw=raw, catalog_id=CAT, ledger_id=self.ledger.ledger_id,
            cache_dir=private, metadata_base_url=BASE,
            fetcher=MemoryMetadata(preview_metadata(self.catalog, raw, version, **options)),
            bootstrap=self.catalog.bootstrap if prior is None else None, prior_raw=prior)

    def project(self):
        return project_catalog(self.ledger, {(MODULE, VERSION): self.inputs["manifest_raw"]})

    def plan_inputs(self):
        keys = [(MODULE, VERSION)]
        return dict(host_raw=encode(pf.fixture_host()),
                    policy_raw=encode(pf.fixture_policy(keys, ledger_id=self.ledger.ledger_id)),
                    request_raw=encode(pf.fixture_request(keys)))

    def test_projected_candidate_to_existing_manager(self):
        args = self.candidate()
        before = (legacy.REGISTRY_ROOT / "index.json").read_bytes()
        original = subprocess.run

        def git_read_only(cmd, **kwargs):
            self.assertEqual(cmd[:3], ["git", "--no-replace-objects", "-C"])
            self.assertIn(cmd[4], ("ls-tree", "cat-file"))
            return original(cmd, **kwargs)

        with patch.object(socket, "socket", side_effect=AssertionError("network")), \
             patch.object(legacy, "install", side_effect=AssertionError("installation")), \
             patch.object(subprocess, "run", side_effect=git_read_only):
            receipt = reserve_projected(**args)
            self.assertEqual(receipt["state_after"], "RESERVED_CANDIDATE")
            self.assertEqual(receipt["event_sequence"], 1)
            raw = self.project()
            # The consumer has only the prior ABI, signed catalog and artifact.
            with patch.object(pb, "verify_projected_build", side_effect=AssertionError("builder")), \
                 patch.object(CandidateLedger, "_audit", side_effect=AssertionError("private ledger")):
                view = self.preview(raw, 2)
                self.assertEqual(view.catalog()["source"], "AUTHENTICATED_CATALOG_PREVIEW")
                self.assertEqual(parse(raw)["schema_version"], "openrgd.catalog-preview.v0.1-candidate")
                a = view.select(MODULE, VERSION)
                self.assertEqual(a["reservation_receipt_sha256"], digest(encode(receipt)))
                self.assertEqual(a["authority_context_sha256"], receipt["authority_context_sha256"])
                self.assertEqual(a["attestation_sha256"], digest(args["attestation_raw"]))
                self.assertEqual(a["builder_policy_sha256"], digest(args["policy_raw"]))
                result = view.verify_artifact(MODULE, VERSION, self.submission.wheel)
                self.assertIs(result["bytes_match"], True)
                with self.assertRaises(AdmissionError):
                    view.verify_artifact(MODULE, VERSION, self.submission.wheel + b"!")
                session = PlanningSession(view)
                self.assertEqual(session.status(MODULE, VERSION)["catalog_state"], "RESERVED_CANDIDATE")
                plan = self.plan_inputs()
                lock = session.plan(**plan)
                self.assertEqual(parse(lock)["releases"][0]["artifact"]["sha256"], digest(self.submission.wheel))
                self.assertIs(session.verify_lock(lock, **plan)["exact_recomputation_match"], True)
                for obj in (a, view.catalog(), parse(lock)):
                    for key in ("installable", "grants_authority"):
                        self.assertIs(obj[key], False)
                for key in ("host_compatibility_verified", "publication_committed",
                            "runtime_evaluated", "package_dependencies_resolved"):
                    self.assertIs(parse(lock)[key], False)
                with self.assertRaises(operation_contract.Rejected):
                    operation_contract.check("Plan", parse(lock))
        self.assertEqual(before, (legacy.REGISTRY_ROOT / "index.json").read_bytes())
        self.assertNotIn("rgd_org_example_word_count", sys.modules)

    def test_projected_tombstones_restart_and_historical_retry(self):
        args = self.candidate()
        receipt = reserve_projected(**args)
        original = self.project()
        prior = self.preview(original, 2).retained_bytes
        plan = self.plan_inputs()
        scope = self.ledger.path, CAT, self.ledger.ledger_id
        for revision, op, state in ((1, "WITHDRAW", "WITHDRAWN"), (2, "REVOKE", "REVOKED")):
            req, notice = control(parse(args["request_raw"]), op, revision)
            # Separate, explicitly test-only disposition authority.
            CandidateLedger(*scope, authorizer=fixture_policy).apply(
                encode(req), args["submitted_proposal_raw"], notice)
            cp = self.ledger.checkpoint()
            self.ledger = CandidateLedger(*scope, minimum_checkpoint=cp)
            raw = self.project()
            view = self.preview(raw, 2 + revision, prior)
            prior = view.retained_bytes
            session = PlanningSession(view)
            self.assertEqual(session.status(MODULE, VERSION)["catalog_state"], state)
            self.assertEqual(parse(original)["entries"][0]["admission"], parse(raw)["entries"][0]["admission"])
            with self.assertRaisesRegex(AdmissionError, "RELEASE_NOT_SELECTABLE"):
                view.select(MODULE, VERSION)
            with self.assertRaisesRegex(PlanningError, "RELEASE_" + state):
                session.plan(**plan)
            retry = dict(args, ledger=self.ledger, bootstrap=None)
            self.assertEqual(reserve_projected(**retry), receipt)
            for change in (dict(attestation_raw=b"other"), dict(tool_wheels={}),
                           dict(owner=replace(self.owner, git_commit="a"*40))):
                with self.assertRaisesRegex(LedgerError, "PROJECTED_RETRY_MISMATCH"):
                    reserve_projected(**dict(retry, **change))
            self.assertEqual(cp, self.ledger.checkpoint())
        with self.assertRaisesRegex(AdmissionError, "CATALOG_CHECKPOINT_ROLLBACK"):
            self.preview(original, 5, prior)


    def test_only_builder_with_separate_key_can_reserve(self):
        for role in ("root", "timestamp", "snapshot", "targets", "publisher"):
            private = self.work / role
            private.mkdir()
            args = self.candidate(role=role)
            with self.subTest(role=role), self.assertRaisesRegex(LedgerError, "BUILDER_ROLE_KEY_REUSE"):
                reserve_projected(**dict(args, cache_dir=private))
            self.assertEqual(self.ledger.checkpoint(), self.start)

    def test_missing_or_different_signed_build_target_is_atomic(self):
        # The second signer and policy are individually valid for these
        # exact bytes. Only one invocation was reviewed by Registry.
        args = self.candidate(target=False)
        with self.assertRaisesRegex(LedgerError, "PROJECTED_REVIEW_REJECTED"):
            reserve_projected(**args)
        self.assertEqual(self.ledger.checkpoint(), self.start)
        args = dict(self.candidate(version=2), bootstrap=None)
        other = builder.signed(self.submission.projection_raw, self.submission.wheel, args["tool_wheels"])
        with self.assertRaisesRegex(LedgerError, "PROJECTED_REVIEW_REJECTED"):
            reserve_projected(**dict(args, **other))
        self.assertEqual(self.ledger.checkpoint(), self.start)
        # Reuse the protected cache after rejection. A correct submission can
        # reserve exactly once, with no reset or re-bootstrap.
        self.assertEqual(reserve_projected(**args)["event_sequence"], 1)

    def test_projected_writer_replays_all_inputs_before_writing(self):
        args = self.candidate()
        changed = dict(args["tool_wheels"])
        changed[next(iter(changed))] += b"!"
        for changes, reason in (
                (dict(attestation_raw=b"{}"), "PROJECTED_BUILD_REJECTED"),
                (dict(tool_wheels=changed), "PROJECTED_BUILD_REJECTED"),
                (dict(submission=replace(self.submission, wheel=b"x")), "PROJECTED_BUILD_REJECTED"),
                (dict(submission=replace(self.submission, projection_raw=b"{}")), "PROJECTED_BUILD_REJECTED"),
                (dict(owner=replace(self.owner, rebuilt_wheel=b"x")), "PROJECTED_REVIEW_REJECTED"),
                (dict(timestamp_sha256=digest(b"wrong")), "PROJECTED_REVIEW_REJECTED")):
            with self.subTest(key=next(iter(changes))), self.assertRaisesRegex(LedgerError, reason):
                reserve_projected(**dict(args, **changes))
            self.assertEqual(self.ledger.checkpoint(), self.start)
            self.assertFalse(any(self.cache.iterdir()))
        req, notice = control(parse(args["request_raw"]), "REVOKE", 1)
        with self.assertRaisesRegex(LedgerError, "PROJECTED_RESERVATION_SCOPE_ONLY"):
            reserve_projected(**dict(args, request_raw=encode(req), review_raw=notice))
        self.assertEqual(self.ledger.checkpoint(), self.start)

    def test_stale_review_cannot_write_after_an_unrelated_event(self):
        args = self.candidate()
        other = build_source_fixture(self.work / "other")
        bundle = self.catalog.bundle(other["inputs"])
        p, e = bundle["submitted_proposal_raw"], bundle["review_raw"]
        req = reserve_request(self.ledger.ledger_id, p, e)
        writer = CandidateLedger(self.ledger.path, CAT, self.ledger.ledger_id, authorizer=fixture_policy)
        writer.apply(encode(req), p, e)
        fresh = self.ledger.checkpoint()
        with self.assertRaisesRegex(LedgerError, "PROJECTED_REVIEW_REJECTED") as stopped:
            reserve_projected(**args)
        self.assertEqual(str(stopped.exception.__cause__), "LEDGER_VIEW_MISMATCH")
        self.assertEqual(self.ledger.checkpoint(), fresh)
        updated = dict(args, checkpoint_raw=fresh, bootstrap=None)
        receipt = reserve_projected(**updated)
        self.assertEqual(receipt["event_sequence"], 2)
        self.assertEqual(receipt["previous_event_sha256"], parse(fresh)["event_sha256"])

    def test_mixed_or_rebound_authority_rejected_even_with_recomputed_receipt(self):
        args = self.candidate()
        original = reserve_projected(**args)
        with self.ledger._transaction(False) as db:
            raw = db.execute("SELECT authority_raw FROM release_events WHERE seq=1").fetchone()[0]
        self.assertEqual(digest(raw), original["authority_context_sha256"])
        c = parse(raw)
        self.assertEqual(c["profile"], pb.CONTEXT)
        self.assertEqual(c["build_review_target_sha256"], digest(encode(c["provenance_review"])))
        intake = c["tuf_review_context"]
        for changes in (dict(profile="TUF_AND_BUILD_PROVENANCE_REVIEW_CANDIDATE"),
                        dict(builder_key_separation_verified=False),
                        dict(build_review_target_sha256=digest(b"different report")),
                        dict(tuf_review_context=dict(intake, projection_sha256=digest(b"other"))),
                        dict(tuf_review_context=dict(intake, ledger_checkpoint_sha256=digest(b"other"))),
                        dict(tuf_review_context=dict(intake, projection_target=BUILD_PATH)),
                        dict(tuf_review_context=dict(intake, timestamp_version=False)),
                        dict(tuf_review_context=dict(intake, trusted_root_sha256="")),
                        dict(tuf_review_context=dict(intake, generated_outputs=5)),
                        dict(tuf_review_context=dict(intake, grants_authority=True))):
            context = encode(dict(c, **changes))
            receipt = make_receipt(parse(args["request_raw"]), args["request_raw"], context, 1, None, None)
            with self.subTest(key=next(iter(changes))), self.assertRaises(AdmissionError):
                project_admission(manifest_raw=self.inputs["manifest_raw"],
                                  proposal_raw=args["submitted_proposal_raw"], review_raw=args["review_raw"],
                                  receipt_raw=encode(receipt), authority_raw=context)

    def test_manager_requires_direct_authenticated_preview_on_projected_key(self):
        reserve_projected(**self.candidate())
        raw = self.project()
        for field in ("bad_signer", "expired", "delegated", "missing"):
            with self.subTest(field=field), self.assertRaises(AdmissionError):
                private = self.work / field
                private.mkdir()
                refresh_preview(catalog_raw=raw, catalog_id=CAT, ledger_id=self.ledger.ledger_id,
                                cache_dir=private, metadata_base_url=BASE,
                                fetcher=MemoryMetadata(preview_metadata(self.catalog, raw, 2, **{field: True})),
                                bootstrap=self.catalog.bootstrap, prior_raw=None)


class ExternalControls(unittest.TestCase):
    def test_visual_is_confined_to_historical_replay(self):
        repo = UPSTREAM / "visual"
        record = parse(historical.PROFILE.read_bytes())
        claim = {k: record[k] for k in ("repository_uri", "git_commit")}
        raw, stage = rc.project(repo, claim, rc.VISUAL)
        # Rebuild from the frozen predecessor separately from the v0.2 projection.
        name, wheel = build(raw, stage)
        reference, rebuilt = build(raw, historical.reconstruct(repo, historical.PROFILE.read_bytes()))
        owner = Selection(repo, claim["repository_uri"], PINS["visual"], record["module_id"],
                          record["module_version"], rc.VISUAL, digest(raw), reference, rebuilt)
        submission = Submission(raw, name, wheel)
        result = review_source(owner, submission)
        self.assertEqual(result["status"], "SOURCE_MATCH_ONLY")
        self.assertEqual((result["selected_inputs"], result["generated_outputs"]), (24, 2))
        self.assertEqual(result["wheel_size_bytes"], 41314)
        self.assertEqual(result["wheel_sha256"],
                         "sha256:48391be92294e24498e2f68fa14f6837f405799d361ad05a2e1cfe3db8067016")
        self.assertFalse(result["release_admitted"])
        print("VISUAL", digest(raw), digest(wheel), flush=True)
        with self.assertRaisesRegex(IntakeError, "HISTORICAL_REPLAY_ONLY"):
            admit_for_review(owner, submission, namespace="org.openrgd", submitted_proposal_raw=b"",
                             review_raw=b"", metadata_files={}, cache_dir=None, bootstrap=None,
                             timestamp_sha256=None, ledger=None, checkpoint_raw=None)

    def test_periph_commands_have_no_passive_recipe(self):
        repo = UPSTREAM / "periph"
        manifest = parse((repo / "packaging/module-manifest.candidate.json").read_bytes())
        self.assertEqual(manifest["registry"]["registration_status"], "not_registered")
        self.assertCountEqual(manifest["distribution"]["python_entrypoints"],
                              ("rgd-periph-control", "rgd-periph-broker"))
        claim = dict(repository_uri=manifest["repository"], git_commit=PINS["periph"])
        with self.assertRaisesRegex(ValueError, "Missing or non-regular"):
            rc.project(repo, claim, rc.RECIPE)
        with self.assertRaisesRegex(ProvenanceError, "SOURCE_ENTRY_LIMIT"):
            source_inventory(repo, PINS["periph"], "rgd_periph_host")
        self.assertFalse(any(k.startswith(("rgd_visual_preview", "rgd_periph_host")) for k in sys.modules))


print("Registry projected review against", CORE, flush=True)
unittest.main(argv=[sys.argv[0]], verbosity=2)
