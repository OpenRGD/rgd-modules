"""Real Profile #9 evidence and independent Registry review."""
import os
from pathlib import Path
import unittest

import application_admission as core
from proposal import digest, encode_proposal as encode, parse
from tools import application_intake as intake

WORK = Path(os.environ["APP_WORK"])


def read(folder):
    return {path.name: path.read_bytes() for path in (WORK / folder).iterdir()}


class ApplicationIntake(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        args = dict(selection_raw=(Path(core.__file__).parent / "applications/profile-9.json").read_bytes(),
                    producer=(WORK.parent / "profile-producer-candidate/producer-evidence.json").read_bytes(),
                    evidence=Path(os.environ["APP_EVIDENCE"]).read_bytes(),
                    application_repo=Path(os.environ["APP_REPO"]), companion_repo=Path(os.environ["COMPANION_REPO"]),
                    wheels=read("wheelhouse"), lock=(WORK / "requirements.lock").read_bytes(),
                    reference_wheels=read("reference"), tool_wheels=read("tools"))
        cls.args = args

    def test_exact_intake_never_promotes(self):
        raw = intake.review(**self.args)
        self.assertEqual(digest(raw), "sha256:c361ad754e8d71406612d13d34bd8f419aeef525119129d4e3e4006208730bcf")
        report = parse(raw)
        self.assertEqual(report["technical_review"], "PASS")
        self.assertEqual(report["release"], "HOLD")
        self.assertEqual(report["release_blockers"][0], "HELD_DEPENDENCY_DOCUMENT")
        self.assertNotIn("APPLICATION_LICENSE_UNDECLARED", report["release_blockers"])
        self.assertEqual(len(report["missing_external_publisher_reviews"]), 7)
        self.assertIs(report["dependency_publishers_verified"], False)
        for flag in ("registry_admitted", "publication_committed", "installable_by_manager", "grants_authority"):
            self.assertIs(report[flag], False)
        self.assertEqual(report["materials_sha256"], digest((WORK / "materials.json").read_bytes()))
        print("REGISTRY_APPLICATION_REVIEW", digest(raw), "HOLD")

    def test_producer_cannot_issue_authority_or_choose_inputs(self):
        for key in ("registry_admitted", "grants_authority", "package_provenance_verified"):
            evidence = encode(dict(parse(self.args["evidence"]), **{key: True}))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "APPLICATION_EVIDENCE_PIN"):
                intake.review(**dict(self.args, evidence=evidence))
        with self.assertRaisesRegex(ValueError, "APPLICATION_SELECTION_PIN"):
            intake.review(**dict(self.args, selection_raw=self.args["selection_raw"] + b" "))

    def test_other_producer_or_pre_license_root(self):
        with self.assertRaisesRegex(ValueError, "APPLICATION_PRODUCER_PIN"):
            intake.review(**dict(self.args, producer=self.args["producer"] + b" "))
        earlier = (Path(core.__file__).parent / "applications/profile-7.lock").read_bytes()
        with self.assertRaisesRegex(ValueError, "APPLICATION_LOCK_PIN"):
            intake.review(**dict(self.args, lock=earlier))

    def test_missing_dependency_swapped_rebuild_and_tool(self):
        missing = dict(self.args["wheels"])
        del missing["pygments-2.20.0-py3-none-any.whl"]
        for key, value in (("wheels", missing), ("reference_wheels", {}), ("tool_wheels", {})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                intake.review(**dict(self.args, **{key: value}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
