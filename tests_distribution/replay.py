"""MOD-DIST-01. Read-only review of three trusted checkouts and a prebuilt wheel.

Run directly with Python 3.12 -IB or -IBO. No provider import, resolution,
installation, journal, service launch or catalog write. Only test fixtures
enter the proposal and planning simulations.
"""
import ast
import configparser
import subprocess
import sys
import tempfile
import tomllib
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from jsonschema import Draft202012Validator
from packaging.specifiers import SpecifierSet
from packaging.utils import parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "core": "f658019b4c2a31b56303629ac1ae46762e68553c",
    "manager": "81839a48a9943288db1c515ff9301867b09fda79",
    "periph": "7741790b65da1ebbd3ee1127162ab98bc89e4300",
}
WHEEL = "rgd_periph_host-0.1.0a1-py3-none-any.whl"
SHA = "sha256:29f6f3b8bd0f2b87d511a825634aa0fb928e32ac45ab3af81cae95e3cff37acd"
PACKAGE = "rgd_periph_host/"
INFO = "rgd_periph_host-0.1.0a1.dist-info/"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True, timeout=15).strip()


def inputs():
    if len(sys.argv) != 5:
        raise SystemExit("Pass Core, Manager, PERIPH checkout directories and the wheel path")
    core, manager, periph, wheel = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    for (name, pin), repo in zip(PINS.items(), (core, manager, periph), strict=True):
        if git(repo, "rev-parse", "HEAD") != pin or git(
            repo, "status", "--porcelain", "--untracked-files=all", "--ignored"
        ):
            raise SystemExit("Expected clean pinned checkout for " + name)
    if wheel.name != WHEEL or wheel.stat().st_size != 24684:
        raise SystemExit("Expected the pinned PERIPH candidate wheel")
    families = ("module-publication", "publication-trust", "release-ledger",
                "build-provenance", "release-admission", "module-planning", "manager-service")
    sys.path[:0] = [str(ROOT), str(manager / "src")] + [
        str(core / "contracts" / family / "v0.1.0") for family in families
    ]
    return manager, periph, wheel.read_bytes()


class DistributionReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (periph / "packaging/module-manifest.candidate.json").read_bytes()
        cls.producer = parse(cls.raw)
        cls.project = tomllib.loads((periph / "packaging/pyproject.toml").read_text())["project"]
        cls.files = inspection.read_archive(wheel)
        cls.meta = inspection.read_headers(cls.files[INFO + "METADATA"])
        cls.key = dict(module_id=cls.producer["module_id"], module_version=cls.producer["version"])

    def test_release_key_and_execution_are_orthogonal(self):
        def valid(fragment, value):
            proposal.validate(proposal.DOCS[1]["$id"] + "#/$defs/" + fragment, value, "INVALID")

        valid("ModuleReleaseKey", self.key)
        with self.assertRaises(proposal.ProposalError):
            valid("ModuleReleaseKey", dict(self.key, module_version=self.project["version"]))
        for mode in ("supervised_service", "on_demand"):
            valid("ExecutionClassification", dict(execution_form="interpreted_module", activation_mode=mode))
        with self.assertRaises(proposal.ProposalError):
            valid("ExecutionClassification", dict(execution_form="python_wheel", activation_mode="on_demand"))

    def test_legacy_rejects_kind_and_prerelease_independently(self):
        schema = parse((legacy.REGISTRY_ROOT / "schemas/module.v0.1.schema.json").read_bytes())
        validator = Draft202012Validator(schema)
        control = legacy.entry(abi.CAL, abi.RELEASE)
        validator.validate(control)
        legacy._validate_descriptor(control)
        self.assertNotIn(self.key["module_id"], {row["id"] for row in legacy.catalog()})
        changed = deepcopy(control)
        changed["distribution"]["kind"] = self.producer["distribution"]["kind"]
        self.assertFalse(validator.is_valid(changed))
        with self.assertRaisesRegex(legacy.RegistryError, "^unsupported distribution kind$"):
            legacy._validate_descriptor(changed)
        other = dict(control, version=self.key["module_version"])
        self.assertFalse(validator.is_valid(other))
        with self.assertRaisesRegex(legacy.RegistryError, "^invalid semantic version$"):
            legacy._validate_descriptor(other)

    def test_local_manifest_cannot_enter_review(self):
        self.assertEqual(self.producer["registry"]["registration_status"], "not_registered")
        for flag in ("auto_install", "auto_start", "operator_authorization", "physical_commissioning"):
            self.assertIs(self.producer["safety"][flag], False)
        with self.assertRaisesRegex(proposal.ProposalError, "^MANIFEST_SHAPE$"):
            proposal.inspect_manifest(self.raw, {})
        with self.assertRaisesRegex(ReviewError, "^INVALID_PROPOSAL_INPUT$"):
            review_publication(self.raw, {}, {"wheel": wheel}, b"{}", b"{}")

    def test_synthetic_service_does_not_infer_wheel(self):
        m, descriptors, artifacts = fixture()
        path = m["extension_descriptors"][0]["path"]
        extension = parse(descriptors[path])
        extension.pop("cli")
        m["command_facades"] = []

        def bind(kind):
            extension["implementation"]["kind"] = kind
            raw = encode(extension)
            m["extension_descriptors"][0]["sha256"] = digest(raw)
            return {path: raw}

        # A declaration with no CLI facade is representable, but the
        # restricted wheel inspector cannot issue a review for this shape.
        mapped = bind("python_package")
        payload = encode(m)
        candidate = encode(proposal.propose(payload, mapped, artifacts, source()))
        with self.assertRaisesRegex(inspection.InspectionError, "^UNSUPPORTED_ARTIFACT_PROFILE$"):
            inspection.inspect_wheel(payload, mapped, artifacts, source(), candidate, "unused.whl")
        service = bind("service")
        with self.assertRaisesRegex(proposal.ProposalError, "^ARTIFACT_KIND_MAPPING_UNSUPPORTED$"):
            proposal.inspect_manifest(encode(m), service)

    def test_synthetic_source_change_conflicts_even_with_identical_artifact(self):
        m, descriptors, artifacts = fixture()
        first = encode(proposal.propose(encode(m), descriptors, artifacts, source()))
        changed = encode(dict(parse(source()), git_commit="b" * 40))
        second = encode(proposal.propose(encode(m), descriptors, artifacts, changed))
        self.assertEqual(proposal.compare_same_key(first, first), "SAME_PROPOSAL")
        with self.assertRaisesRegex(proposal.ProposalError, "^RELEASE_KEY_CONTENT_CONFLICT$"):
            proposal.compare_same_key(first, second)

    def test_whole_source_limit_still_applies(self):
        self.assertEqual(len(git(periph, "ls-tree", "-r", "HEAD").splitlines()), 160)
        with self.assertRaisesRegex(provenance.ProvenanceError, "^SOURCE_ENTRY_LIMIT$"):
            provenance.source_inventory(periph, PINS["periph"], "rgd_periph_host")

    def test_exact_wheel_record_and_mutation(self):
        self.assertEqual(digest(wheel), SHA)
        self.assertEqual(len(self.files), 18)
        inspection.check_record(self.files, INFO + "RECORD")
        changed = self.files.copy()
        changed[PACKAGE + "control_cli.py"] += b"\n"
        with self.assertRaisesRegex(inspection.InspectionError, "^WHEEL_RECORD_MISMATCH$"):
            inspection.check_record(changed, INFO + "RECORD")

    def test_allowlisted_sources_and_schema_resources(self):
        paths = {name: periph / "services/peripheral-manager" / name for name in
                 ("control_cli.py", "host_broker.py", "recovery_state.py", "contract_validation.py")}
        snapshot = parse((periph / "provenance/source-snapshot.json").read_bytes())
        for entry in snapshot["entries"]:
            path = periph / entry["destination_path"]
            if path.name.endswith(".schema.json"):
                self.assertEqual(digest(path.read_bytes()), "sha256:" + entry["sha256"])
                paths["schemas/" + path.name] = path
        self.assertEqual(len(paths), 11)
        expected = {PACKAGE + name: path.read_bytes() for name, path in paths.items()}
        expected[PACKAGE + "__init__.py"] = b'"""RGD-PERIPH host candidate; no auto-start."""\n'
        self.assertEqual({n: b for n, b in self.files.items() if not n.startswith(INFO)}, expected)
        self.assertEqual(self.files[INFO + "licenses/LICENSE"], (periph / "LICENSE").read_bytes())

    def test_scripts_are_not_a_command_plugin(self):
        config = configparser.ConfigParser(interpolation=None)
        config.optionxform = str
        config.read_string(self.files[INFO + "entry_points.txt"].decode())
        self.assertEqual(config.sections(), ["console_scripts"])
        scripts = dict(config["console_scripts"])
        self.assertEqual(self.project["scripts"], scripts)
        self.assertCountEqual(scripts, self.producer["distribution"]["python_entrypoints"])
        self.assertEqual(set(scripts), {"rgd-periph-control", "rgd-periph-broker"})
        self.assertNotIn(PACKAGE + "module.openrgd.json", self.files)
        for target in scripts.values():
            module, symbol = target.split(":")
            tree = ast.parse(self.files[module.replace(".", "/") + ".py"])
            self.assertIn(symbol, {node.name for node in tree.body if isinstance(node, ast.FunctionDef)})

    def test_tag_does_not_determine_python_or_dependency_lock(self):
        name, version, build, tags = parse_wheel_filename(WHEEL)
        self.assertEqual((name, str(version), build), (self.project["name"], self.project["version"], ()))
        self.assertEqual({str(t) for t in tags}, {"py3-none-any"})
        for key in ("Name", "Version"):
            value = inspection.field(self.meta, key)
            self.assertEqual(value, self.project[key.lower()])
            self.assertEqual(value, self.producer["python_distribution" if key == "Name" else "python_version"])
        requires = SpecifierSet(inspection.field(self.meta, "Requires-Python"))
        self.assertEqual(requires, SpecifierSet(self.project["requires-python"]))
        self.assertIn("3.12", requires)
        self.assertNotIn("3.10", requires)
        self.assertNotIn("3.13", requires)
        self.assertCountEqual(self.meta.get_all("Requires-Dist"), self.project["dependencies"])

        def rows(path):
            return {line for line in (periph / path).read_text().splitlines() if line and not line.startswith("#")}

        main = rows(self.producer["distribution"]["dependencies_lock"])
        lab = rows("requirements-host.py310-linux-x86_64.lock.txt")
        self.assertEqual((len(main), len(lab), len(main & lab)), (8, 8, 7))
        for line in main:
            self.assertRegex(line, r"^[A-Za-z0-9._-]+==[0-9.]+ --hash=sha256:[0-9a-f]{64}$")
        self.assertTrue(set(self.project["dependencies"]) <= {line.split()[0] for line in main})
        self.assertEqual({line.split()[0] for line in main - lab}, {"rpds-py==2026.9.1"})
        self.assertEqual({line.split()[0] for line in lab - main}, {"rpds-py==0.30.0"})

    def test_synthetic_preview_is_inert_even_on_tag_match(self):
        # Synthetic graph only. No PERIPH admission, TUF, remote or publisher claim.
        raw = encode(pf.fixture_catalog({pf.A: []}))
        catalog = validate_catalog(raw, pf.CAT, pf.LID)
        entry = catalog["entries"][0]["admission"]
        with self.assertRaisesRegex(AdmissionError, "^ADMISSION_SHAPE$"):
            checked("AdmissionRecord", dict(entry, artifacts=[entry["artifact"]]))
        for version, arch in (("3.10.0", "x86_64"), ("3.12.0", "aarch64"), ("3.12.0", "x86_64")):
            host = encode(pf.fixture_host(python_version=version, architecture=arch))
            policy = encode(pf.fixture_policy([pf.A]))
            request = encode(pf.fixture_request([pf.A]))
            lock = parse(_plan(raw, catalog, host, policy, request))
            self.assertEqual(lock["releases"][0]["artifact_profile_check"], "DECLARED_WHEEL_TAG_MATCH")
            for flag in ("installable", "host_compatibility_verified", "package_dependencies_resolved",
                         "runtime_evaluated", "grants_authority"):
                self.assertIs(lock[flag], False)
            with self.assertRaisesRegex(inst.InstallError, "^INSTALL_INPUT_SHAPE$"):
                inst.request_from_bytes(encode(lock))

    def test_synthetic_preview_retains_withdrawals_and_revocations(self):
        for state, reason in (("WITHDRAWN", "RELEASE_WITHDRAWN"), ("REVOKED", "RELEASE_REVOKED")):
            raw = encode(pf.fixture_catalog({pf.A: []}, {pf.A: state}))
            catalog = validate_catalog(raw, pf.CAT, pf.LID)
            with self.assertRaisesRegex(PlanningError, "^" + reason + "$"):
                _plan(raw, catalog, encode(pf.fixture_host()), encode(pf.fixture_policy([pf.A])),
                      encode(pf.fixture_request([pf.A])))

    def test_actual_manager_prepare_and_operation_plan(self):
        schema = manager / "contracts/manager-install/v0.1.0/manager-install.schema.json"
        self.assertEqual(abi.schema_bytes(), schema.read_bytes())
        cal = legacy.entry(abi.CAL, abi.RELEASE)
        request = dict(schema_version=inst.REQUEST, module_id=abi.CAL, module_version=abi.RELEASE,
                       mode="source_only", grants_authority=False)
        with tempfile.TemporaryDirectory() as temp, patch.object(
            subprocess, "Popen", side_effect=AssertionError("unexpected child process")
        ), patch.object(legacy, "install", side_effect=AssertionError("unexpected install")):
            root = Path(temp)
            engine = inst.InstallationEngine(root)
            policy = encode(dict(schema_version=inst.POLICY, prefix_sha256=inst.prefix_digest(root),
                                 allowed_releases=[dict(module_id=abi.CAL, module_version=abi.RELEASE,
                                                        descriptor_sha256=digest(encode(cal)), modes=["source_only"])],
                                 grants_authority=False, allow_build_scripts=False))
            plan = abi.decode("Plan", engine.prepare(policy_raw=policy, request_raw=encode(request)))
            self.assertIs(plan["requires_explicit_approval"], True)
            self.assertIs(plan["grants_authority"], False)
            for field, value in self.key.items():
                with self.assertRaisesRegex(abi.Rejected, "^BAD_PLAN$"):
                    abi.check("Plan", {**plan, field: value})
            with self.assertRaisesRegex(inst.InstallError, "^EXACT_LEGACY_KEY_REQUIRED$"):
                engine.prepare(policy_raw=policy, request_raw=encode({**request, **self.key}))
            with self.assertRaisesRegex(inst.InstallError, "^LEGACY_INSTALL_MODE_REQUIRED$"):
                engine.prepare(policy_raw=policy, request_raw=encode(dict(request, mode="python_wheel")))
            self.assertEqual(list(root.iterdir()), [])

    def test_operation_channel_rejects_preview_and_start(self):
        params = dict(job_id="1" * 32, source_kind="LEGACY_LOCAL", source_sha256=SHA, request_utf8="{}")
        # Grammar only. The inner request is validated separately by the owner.
        abi.request("2" * 32, "fixture", "install.prepare", params)
        for change in (dict(source_kind="CATALOG_PREVIEW"), dict(auto_start=True), dict(wheel=WHEEL)):
            with self.assertRaisesRegex(abi.Rejected, "^BAD_REQUEST$"):
                abi.request("2" * 32, "fixture", "install.prepare", {**params, **change})
        self.assertFalse(any(name.endswith((".activate", ".start")) for name in abi.METHODS))
        self.assertFalse(any(m == "rgd_periph_host" or m.startswith("rgd_periph_host.") for m in sys.modules))


if __name__ == "__main__":
    manager, periph, wheel = inputs()
    import planning_fixture as pf
    import proposal
    import provenance
    import wheel_inspection as inspection
    from catalog_contract import AdmissionError, checked, validate_catalog
    from conformance import fixture, source
    from planning_contract import PlanningError
    from proposal import digest, encode_proposal as encode, parse
    from rgd_module_manager import installation as inst, operation_contract as abi
    from rgd_module_manager.planning import _plan
    from rgd_registry import core as legacy
    from tools.review_publication import ReviewError, review_publication

    unittest.main(argv=[sys.argv[0]], verbosity=2)
