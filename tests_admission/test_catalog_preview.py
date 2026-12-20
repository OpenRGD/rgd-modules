"""Real source/build/TUF/ledger -> authenticated read-only catalog consumer."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from tuf.api.metadata import Targets,Snapshot,Timestamp,MetaFile,TargetFile,Delegations,DelegatedRole
from proposal import parse,digest,encode_proposal
from provenance_fixture import build_source_fixture,verification_inputs,PACKAGE
from test_trusted_review import CatalogFixture,NAMESPACE,sign
from test_release_ledger import reserve_request,control,CAT
from tools.release_ledger import CandidateLedger
from tools.provenance_ledger_authority import provenance_reservation_authorizer
from tools.review_trusted_candidate import MemoryMetadata,BASE
from tools.project_catalog import project_catalog
from tools.catalog_preview_client import read_authenticated_preview,TARGET
from catalog_contract import AdmissionError,select_preview,verify_preview_artifact
from rgd_registry import core as legacy

def preview_metadata(catalog,raw,version,*,bad_signer=False,expired=False,delegated=False,missing=False):
    # Test-only independent registry signing process. No production keys.
    target=TargetFile.from_data(TARGET,raw)
    key=catalog.keys["publisher"].public_key
    role=DelegatedRole("publisher-"+NAMESPACE,[key.keyid],1,True,paths=[TARGET])
    child=Targets(version=version,expires=catalog.expiry,targets={TARGET:target})
    child_raw=sign(child,catalog.keys["publisher"])
    top=Targets(version=version,expires=catalog.expiry,
        targets={} if delegated or missing else {TARGET:target},
        delegations=Delegations({key.keyid:key},roles={role.name:role}) if delegated else None)
    top_raw=sign(top,catalog.keys["publisher"] if bad_signer else catalog.keys["targets"])
    meta={"targets.json":MetaFile.from_data(version,top_raw,["sha256"])}
    if delegated:meta[role.name+".json"]=MetaFile.from_data(version,child_raw,["sha256"])
    snap_raw=sign(Snapshot(version=version,expires=catalog.expiry,meta=meta),catalog.keys["snapshot"])
    stamp=Timestamp(version=version,expires=datetime.now(timezone.utc)-timedelta(days=1) if expired else catalog.expiry,
                    snapshot_meta=MetaFile.from_data(version,snap_raw,["sha256"]))
    files={"timestamp.json":sign(stamp,catalog.keys["timestamp"]),
           f"{version}.snapshot.json":snap_raw,f"{version}.targets.json":top_raw}
    if delegated:files[f"{version}.{role.name}.json"]=child_raw
    return files

class AdmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.build.cleanup)
        cls.fixture=build_source_fixture(cls.build.name)
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.path=self.root/"ledger.sqlite"
        self.writer_cache=self.root/"writer";self.writer_cache.mkdir()
        self.reader_cache=self.root/"reader";self.reader_cache.mkdir()
        self.lid=str(uuid4());self.catalog=CatalogFixture()
        self.inputs=deepcopy(self.fixture["inputs"])
        self.bundle=self.catalog.bundle(self.inputs)
        self.prov=verification_inputs(self.fixture,self.inputs)
        self.request=reserve_request(self.lid,self.bundle["submitted_proposal_raw"],self.bundle["review_raw"])
        self.raw=encode_proposal(self.request)
        self.ledger=CandidateLedger.initialize(self.path,CAT,self.lid)
        self.key=(self.request["module_id"],self.request["module_version"])
        self.manifests={self.key:self.inputs["manifest_raw"]}
    def reserve(self):
        auth=provenance_reservation_authorizer(**self.inputs,catalog_id=CAT,ledger_id=self.lid,namespace=NAMESPACE,
            metadata_files=self.bundle["metadata_files"],cache_dir=self.writer_cache,bootstrap=self.catalog.bootstrap,
            attestation_raw=self.prov["attestation_raw"],policy_raw=self.prov["policy_raw"],
            local_repository=self.fixture["repository"])
        l=CandidateLedger(self.path,CAT,self.lid,authorizer=auth)
        return l.apply(self.raw,self.bundle["submitted_proposal_raw"],self.bundle["review_raw"])
    def view(self):
        return project_catalog(self.ledger,self.manifests)
    def read(self,raw,version=2,*,prior=None,files=None,**kw):
        return read_authenticated_preview(catalog_raw=raw,catalog_id=CAT,ledger_id=self.lid,
            cache_dir=self.reader_cache,metadata_base_url=BASE,
            fetcher=MemoryMetadata(files if files is not None else preview_metadata(self.catalog,raw,version,**kw)),
            bootstrap=self.catalog.bootstrap if prior is None else None,prior_raw=prior)
    def dispose(self,op,revision):
        # Explicit test-only control authority, not a production signer.
        req,e=control(self.request,op,revision)
        l=CandidateLedger(self.path,CAT,self.lid,authorizer=lambda *args:b"test-only disposition")
        return l.apply(encode_proposal(req),self.bundle["submitted_proposal_raw"],e)
    def test_real_verified_reservation_to_authenticated_manager_preview(self):
        before=(legacy.REGISTRY_ROOT/"index.json").read_bytes()
        receipt=self.reserve();raw=self.view()
        # Consumer must not need the private ledger or execute the builder verifier.
        with patch("tools.release_ledger.CandidateLedger._audit",side_effect=AssertionError("ledger")),\
             patch("provenance.verify_provenance",side_effect=AssertionError("builder")):
            c=self.read(raw)
            a=select_preview(c,*self.key)
            result=verify_preview_artifact(a,self.inputs["artifact_bytes"]["wheel"])
        self.assertTrue(result["bytes_match"])
        self.assertFalse(result["installable"]);self.assertFalse(a["publication_committed"])
        self.assertEqual(a["reservation_receipt_sha256"],digest(encode_proposal(receipt)))
        self.assertEqual(a["authority_context_sha256"],receipt["authority_context_sha256"])
        self.assertEqual(before,(legacy.REGISTRY_ROOT/"index.json").read_bytes())
        self.assertNotIn(PACKAGE,sys.modules)
    def test_actual_withdrawal_and_revocation_keep_tombstone(self):
        self.reserve();old=self.view();self.read(old)
        self.dispose("WITHDRAW",1);withdrawn=self.view();w=self.read(withdrawn,3,prior=old)
        self.assertEqual(w["entries"][0]["state"],"WITHDRAWN")
        self.dispose("REVOKE",2);revoked=self.view();r=self.read(revoked,4,prior=withdrawn)
        self.assertEqual(r["entries"][0]["state"],"REVOKED")
        self.assertEqual(parse(old)["entries"][0]["admission"],r["entries"][0]["admission"])
        with self.assertRaisesRegex(AdmissionError,"RELEASE_NOT_SELECTABLE"):select_preview(r,*self.key)
        with self.assertRaises(AdmissionError):self.read(old,2,prior=revoked)
    def test_altered_target_bytes_rejected(self):
        self.reserve();raw=self.view()
        with self.assertRaisesRegex(AdmissionError,"CATALOG_TRUST_REJECTED"):
            self.read(raw+b" ",files=preview_metadata(self.catalog,raw,2))
    def test_producer_signature_not_registry_catalog_authority(self):
        self.reserve();raw=self.view()
        with self.assertRaisesRegex(AdmissionError,"CATALOG_TRUST_REJECTED"):self.read(raw,bad_signer=True)
    def test_delegated_catalog_target_not_direct_registry_target(self):
        self.reserve();raw=self.view()
        with self.assertRaisesRegex(AdmissionError,"DIRECT_CATALOG_TARGET_REQUIRED"):self.read(raw,delegated=True)
    def test_expired_metadata(self):
        self.reserve()
        with self.assertRaisesRegex(AdmissionError,"CATALOG_TRUST_REJECTED"):self.read(self.view(),expired=True)
    def test_missing_catalog_target(self):
        self.reserve()
        with self.assertRaisesRegex(AdmissionError,"DIRECT_CATALOG_TARGET_REQUIRED"):self.read(self.view(),missing=True)
    def test_signed_same_key_rewrite_rejected_even_with_new_metadata(self):
        self.reserve();old=self.view();self.read(old)
        self.dispose("WITHDRAW",1)
        bad=parse(self.view());bad["entries"][0]["admission"]["display_name"]="rewritten"
        with self.assertRaisesRegex(AdmissionError,"IMMUTABLE_ADMISSION_CONFLICT"):
            self.read(encode_proposal(bad),3,prior=old)
    def test_signed_newer_metadata_cannot_rollback_ledger(self):
        self.reserve();old=self.view();self.read(old)
        self.dispose("REVOKE",1);revoked=self.view();self.read(revoked,3,prior=old)
        with self.assertRaisesRegex(AdmissionError,"CATALOG_CHECKPOINT_ROLLBACK"):self.read(old,4,prior=revoked)
    def test_missing_manifest_and_old_context_never_project(self):
        # Do not silently upgrade a TUF-only/legacy candidate context.
        with self.assertRaisesRegex(AdmissionError,"CATALOG_MANIFEST_SET_MISMATCH"):self.view()
        l=CandidateLedger(self.path,CAT,self.lid,authorizer=lambda *args:encode_proposal({"profile":"TUF_OFFLINE_REVIEW_CANDIDATE"}))
        l.apply(self.raw,self.bundle["submitted_proposal_raw"],self.bundle["review_raw"])
        with self.assertRaisesRegex(AdmissionError,"PROVENANCE_CONTEXT_REQUIRED"):self.view()
    def test_reset_and_missing_retained_view_rejected(self):
        self.reserve();raw=self.view();self.read(raw)
        with self.assertRaisesRegex(AdmissionError,"BOOTSTRAP_RESET_FORBIDDEN"):self.read(raw,3)
        with self.assertRaisesRegex(AdmissionError,"RETAINED_VIEW_REQUIRED"):
            read_authenticated_preview(catalog_raw=raw,catalog_id=CAT,ledger_id=self.lid,
                cache_dir=self.reader_cache,metadata_base_url=BASE,fetcher=MemoryMetadata(preview_metadata(self.catalog,raw,3)),
                bootstrap=None,prior_raw=None)
    def test_wrong_scope_and_artifact_never_match(self):
        self.reserve();raw=self.view();c=self.read(raw);a=select_preview(c,*self.key)
        with self.assertRaisesRegex(AdmissionError,"ARTIFACT_BYTES_MISMATCH"):
            verify_preview_artifact(a,b"not original")
        with self.assertRaisesRegex(AdmissionError,"CATALOG_SCOPE_MISMATCH"):
            read_authenticated_preview(catalog_raw=raw,catalog_id="org.other.catalog",ledger_id=self.lid,
                cache_dir=self.reader_cache,metadata_base_url=BASE,fetcher=MemoryMetadata(preview_metadata(self.catalog,raw,3)),
                bootstrap=None,prior_raw=raw)

if __name__=="__main__":unittest.main(verbosity=2)
