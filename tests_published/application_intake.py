"""Real Profile #8 evidence and independent Registry review."""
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
        args = dict(selection_raw=(Path(core.__file__).parent / "applications/profile-7.json").read_bytes(),
                    evidence=Path(os.environ["APP_EVIDENCE"]).read_bytes(),
                    application_repo=Path(os.environ["APP_REPO"]), companion_repo=Path(os.environ["COMPANION_REPO"]),
                    wheels=read("wheelhouse"), lock=(WORK / "requirements.lock").read_bytes(),
                    reference_wheels=read("reference"), tool_wheels=read("tools"))
        cls.args = args

    def test_exact_intake_never_promotes(self):
        raw = intake.review(**self.args)
        self.assertEqual(digest(raw), "sha256:d7153552fbbd9f95287ac088222924d5ac8306aa63af2a542384b69058b7e28f")
        report = parse(raw)
        self.assertEqual(report["technical_review"], "PASS")
        self.assertEqual(report["release"], "HOLD")
        self.assertEqual(report["release_blockers"][:2], ["APPLICATION_LICENSE_UNDECLARED", "HELD_DEPENDENCY_DOCUMENT"])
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

    def test_missing_dependency_swapped_rebuild_and_tool(self):
        missing = dict(self.args["wheels"])
        del missing["pygments-2.20.0-py3-none-any.whl"]
        for key, value in (("wheels", missing), ("reference_wheels", {}), ("tool_wheels", {})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                intake.review(**dict(self.args, **{key: value}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
