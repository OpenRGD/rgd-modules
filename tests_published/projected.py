"""Run with the workflow's pinned wheel directory. No external project input."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import projected_build as pb
import projected_fixture as builder
import test_trusted_review as trust
from catalog_contract import AdmissionError
from proposal import digest, encode_proposal as encode, parse
from published_release import select_published
from test_publication import prepare, signed_view
from test_release_ledger import CAT, reserve_request
from tools.projected_reservation import reserve_projected
from tools.projected_review import Selection, Submission, _inspect
from tools.published_catalog import initialize_publications, outbox, publish, reconcile
from tools.release_ledger import CandidateLedger


class ProjectedPublication(unittest.TestCase):
    def test_independent_projected_build_to_paired_targets(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        store, reviewer, writer, reader = (root / n for n in ("producer", "review", "writer", "reader"))
        for path in (store, reviewer, writer, reader):
            path.mkdir()
        producer = builder.sample(store, tools)
        rebuilt = builder.sample(reviewer, tools)
        raw, wheel = producer["projection_raw"], producer["wheel"]
        signed = builder.signed(raw, wheel, tools)
        report = pb.verify_projected_build(**rebuilt, **signed)
        module, version = key = report["module_id"], report["module_version"]
        owner = Selection(rebuilt["local_repository"], report["repository_uri"], report["git_commit"],
                          module, version, parse(raw)["recipe"], report["projection_sha256"],
                          rebuilt["filename"], rebuilt["wheel"])
        submission = Submission(raw, producer["filename"], wheel)
        inputs = dict(_inspect(owner, submission)[0], filename=submission.filename)
        catalog = trust.CatalogFixture()
        ledger = CandidateLedger.initialize(root / "ledger.sqlite", CAT, str(uuid4()))
        extra = {f"projections/{module}/{version}.json": raw,
                 f"build-reviews/{module}/{version}.json": encode(report)}
        namespace = module.rsplit(".", 1)[0]
        with patch.multiple(trust, NAMESPACE=namespace, ROLE="publisher-" + namespace):
            bundle = catalog.bundle(inputs, extra_targets=extra)
            req = reserve_request(ledger.ledger_id, bundle["submitted_proposal_raw"], bundle["review_raw"])
            reserve_projected(owner, submission, request_raw=encode(req), namespace=namespace,
                              cache_dir=writer, bootstrap=catalog.bootstrap,
                              timestamp_sha256=digest(bundle["metadata_files"]["timestamp.json"]),
                              ledger=ledger, checkpoint_raw=ledger.checkpoint(), tool_wheels=tools,
                              **bundle, **signed)
            manifests = {key: inputs["manifest_raw"]}
            floor = initialize_publications(ledger, manifests)
            missing = prepare(ledger, manifests, floor, key, inputs, signed, writer, catalog,
                              projection_raw=raw)
            with self.assertRaises(AdmissionError):
                publish(**missing)
            self.assertEqual(outbox(ledger, manifests, prior=floor), floor)
            args = prepare(ledger, manifests, floor, key, inputs, signed, writer, catalog,
                           extra=extra, projection_raw=raw, version=3)
            receipt = publish(**args)
            current = outbox(ledger, manifests, prior=floor)
            view = signed_view(catalog, inputs, current, reader, version=4)
            pair = reconcile(ledger, manifests, floor=floor, **view)
        admission, selected = select_published(pair, *key)
        self.assertEqual(selected, receipt)
        self.assertEqual(admission["artifact"]["sha256"], digest(wheel))
        self.assertFalse(selected["installable"])
        self.assertFalse(selected["grants_authority"])
        print("PROJECTED", module, version, digest(wheel), flush=True)

        # The old consumer receives its unchanged bundle and the same top-level
        # metadata, including the additional target commitment. No writer on path.
        consumer = root / "consumer"
        bundle_path = consumer / "bundle"
        inbox = consumer / "inbox" / digest(wheel)[7:]
        for path in (consumer, bundle_path, inbox.parent, inbox):
            path.mkdir(mode=0o700)
        files = {"root.json": catalog.bootstrap, "catalog.json": current[0]}
        for role in ("timestamp.json", "4.snapshot.json", "4.targets.json"):
            files[role.removeprefix("4.")] = view["fetcher"].files[role]
        proofs = {submission.filename: wheel, "proposal.json": producer["submitted_proposal_raw"],
                  "policy.json": signed["policy_raw"], "envelope.json": signed["attestation_raw"],
                  "provenance.json": encode(report)}
        for directory, data in ((bundle_path, files), (inbox, proofs)):
            for name, blob in data.items():
                target = directory / name
                target.write_bytes(blob)
                target.chmod(0o600)
        subprocess.run([sys.executable, "-IBO" if sys.flags.optimize else "-IB",
                        Path(__file__).with_name("paired_consumer.py").resolve(), manager, core],
                       cwd=consumer, check=True, timeout=30)


if __name__ == "__main__":
    tools = builder.archives(sys.argv.pop(1))
    manager, core = (Path(sys.argv.pop(1)).resolve(strict=True) for _ in range(2))
    unittest.main(verbosity=2)
