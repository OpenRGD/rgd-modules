"""Recheck the actual Profile selection through the existing Registry intake."""
import json
import os
from pathlib import Path
import unittest

import application_admission as core
import application_index
import application_source_trust as source
from proposal import digest, parse
from tools import application_source_resolution as resolution

WORK=Path(os.environ["APP_WORK"])
SOURCE=Path(os.environ["APP_SOURCE_REPOS"])
OUT=Path(os.environ["APP_SOURCE_REPORT"])


def read(folder):
    return {p.name:p.read_bytes() for p in (WORK/folder).iterdir()}


class ApplicationSourceResolution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base=Path(core.__file__).parent/"applications"
        raw=(base/"profile-9-source-selection.json").read_bytes()
        rows=source.selection(raw,resolution.SOURCE_SELECTION)["sources"]
        cls.inputs=dict(source_selection_raw=raw,
            repositories={r["filename"]:SOURCE/r["filename"]/"repo" for r in rows},
            index_observations=application_index.observations(rows, SOURCE, WORK/"wheelhouse"),
            materials=(WORK/"materials.json").read_bytes(),
            intake_inputs=dict(selection_raw=(base/"profile-9.json").read_bytes(),
                producer=(WORK.parent/"profile-producer-candidate/producer-evidence.json").read_bytes(),
                evidence=Path(os.environ["APP_EVIDENCE"]).read_bytes(),
                application_repo=Path(os.environ["APP_REPO"]), companion_repo=Path(os.environ["COMPANION_REPO"]),
                wheels=read("wheelhouse"), lock=(WORK/"requirements.lock").read_bytes(),
                reference_wheels=read("reference"), tool_wheels=read("tools")))

    def test_prepare_exact_seven_owner_decisions_without_admitting(self):
        raw=resolution.prepare(**self.inputs)
        doc=parse(raw)
        self.assertEqual(doc["matched_external_payloads"],7)
        self.assertEqual(sum(r["compared_count"] for r in doc["dependencies"]),562)
        self.assertEqual(doc["alternative_approval_count"],0)
        self.assertTrue(all(r["decision"]=="OWNER_APPROVAL_REQUIRED" and not r["publisher_verified"]
                            for r in doc["dependencies"]))
        self.assertEqual(len(doc["held_documents"]),1)
        self.assertEqual(doc["held_documents"][0]["path"],"typer/.agents/skills/typer/SKILL.md")
        self.assertTrue(doc["held_documents"][0]["source_bytes_matched"])
        self.assertEqual(doc["held_documents"][0]["decision"],"OWNER_APPROVAL_REQUIRED")
        self.assertEqual(doc["release"],"HOLD")
        for flag in ("registry_admitted","publication_committed","installable_by_manager","grants_authority"):
            self.assertIs(doc[flag],False)
        OUT.mkdir(parents=True,exist_ok=True)
        (OUT/"alternative-dependency-resolution.json").write_bytes(raw)
        print("REGISTRY_APPLICATION_SOURCE_RESOLUTION",digest(raw),"7/7 candidates; 0 approvals; HOLD")

    def test_changed_selection_or_missing_source_refused(self):
        with self.assertRaisesRegex(ValueError,"SOURCE_TRUST_SELECTION_PIN"):
            resolution.prepare(**dict(self.inputs,source_selection_raw=self.inputs["source_selection_raw"]+b" "))
        incomplete=dict(self.inputs["repositories"])
        incomplete.pop(next(iter(incomplete)))
        with self.assertRaisesRegex(ValueError,"SOURCE_TRUST_SCOPE"):
            resolution.prepare(**dict(self.inputs,repositories=incomplete))


if __name__=="__main__":
    unittest.main(verbosity=2)
