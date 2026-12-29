"""MOD-DIST-01C. Replay public catalog bytes from an external module review.

No producer checkout, wheel, private ledger, production keys or installer calls.
The original review is a separate acceptance. This checks only consumption of
the frozen output under fresh disposable TUF metadata and a pinned policy.
"""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
REGISTRY = HERE.parent
if __name__ != "__main__" or len(sys.argv) != 2:
    raise SystemExit("Pass the upstream checkout directory")
up = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(REGISTRY))
from tools.check_projected_source import trusted_checkout

manager = (up/"manager").resolve(strict=True)
trusted_checkout(manager, "81839a48a9943288db1c515ff9301867b09fda79")
pins = json.loads((manager/"UPSTREAM_PINS.json").read_bytes())["sources"]
core, legacy = (up/"consumer").resolve(strict=True), (up/"legacy").resolve(strict=True)
trusted_checkout(core, pins["core"]["commit"])
trusted_checkout(legacy, pins["registry_legacy"]["commit"])
shared = [str(manager/"src")] + [str(core/"contracts"/family/"v0.1.0") for family in (
    "module-publication", "release-ledger", "release-admission", "module-planning", "manager-service")]
sys.path[:0] = shared + [str(legacy)]
sys.path.extend(str(core/"contracts"/family/"v0.1.0") for family in ("publication-trust", "build-provenance"))
sys.path.extend(str(REGISTRY/family) for family in ("tests_trust", "tests_ledger", "tests_admission"))

from proposal import digest, encode_proposal as encode, parse
from catalog_contract import AdmissionError
from rgd_module_manager.installation import InstallationEngine
from rgd_module_manager.jobs import JobJournal
from rgd_module_manager.planning import open_planning_session
from rgd_module_manager.service import ManagerService
from rgd_module_manager.transport import UnixServer
from test_catalog_preview import preview_metadata
from test_trusted_review import CatalogFixture
from tools.review_trusted_candidate import BASE, MemoryMetadata

# Each consumer gets only Manager and its original Core wire contracts.
CLIENT = """import json,sys
sys.path[:0]=json.loads(sys.argv.pop(1))
from rgd_module_manager.consumer_cli import main
raise SystemExit(main())
"""


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def exchange(directory, service, *args, error=None):
    endpoint = directory/"reader.sock"
    with UnixServer(endpoint, service, io_timeout=10) as server:
        server.sock.settimeout(15)
        th = threading.Thread(target=server.serve_one)
        th.start()
        try:
            proc = subprocess.run([sys.executable, "-IBO" if sys.flags.optimize else "-IB",
                                   "-c", CLIENT, json.dumps(shared), "--socket", str(endpoint), *args],
                                  capture_output=True, timeout=20)
        finally:
            th.join(timeout=16)
            require(not th.is_alive(), "reader timeout")
    require(not endpoint.exists(), "socket cleanup")
    require(proc.returncode == (2 if error else 0), (proc.returncode, proc.stderr[:250]))
    reply = parse(proc.stdout)
    require(reply["service_instance_id"] == service.instance_id and reply["grants_authority"] is False,
            "service instance or authority")
    require(reply["error"] == ({"code": error} if error else None), reply["error"])
    return reply["result"]


def run(root):
    vector = parse((HERE/"independent-preview.json").read_bytes())
    policy = vector["policy"]
    release, = vector["request"]["roots"]
    key = release["module_id"], release["module_version"]
    req = root/"plan-request.json"
    req.write_bytes(encode(vector["request"]))
    cache = root/"cache"
    cache.mkdir()
    owner = CatalogFixture()
    engine = InstallationEngine(root)
    JobJournal.initialize(engine)
    journal = JobJournal(engine, read_only=True)
    require(not journal.list(), "expected empty journal")
    default = ManagerService(engine, journal)
    require(exchange(root, default, "describe")["discovery_sources"] == ["LEGACY_LOCAL"], "baseline")
    exchange(root, default, "discover", "CATALOG_PREVIEW", error="SOURCE_UNAVAILABLE")
    prior = None

    def refresh(raw, version):
        return open_planning_session(catalog_raw=raw, catalog_id=policy["catalog_id"],
            ledger_id=policy["ledger_id"], cache_dir=cache, metadata_base_url=BASE,
            fetcher=MemoryMetadata(preview_metadata(owner, raw, version)),
            bootstrap=owner.bootstrap if prior is None else None, prior_raw=prior)

    states = ("RESERVED_CANDIDATE", "WITHDRAWN", "REVOKED")
    for n, (state, item) in enumerate(zip(states, vector["views"], strict=True), start=1):
        raw = encode(item["catalog"])
        require(digest(raw) == item["sha256"], "snapshot changed")
        session = refresh(raw, n)
        prior = session.retained_bytes
        row, = parse(prior)["entries"]
        require(row["admission"]["reservation_receipt_sha256"] == vector["receipt_sha256"],
                "reservation commitment changed")
        service = ManagerService(engine, journal, preview_session=session,
                                 host_raw=encode(vector["host"]), policy_raw=encode(policy))
        desc = exchange(root, service, "describe")
        require(desc["mode"] == "READ_ONLY" and desc["mutation_supported"] is False
                and desc["preview_snapshot_sha256"] == digest(raw), "read-only view")
        status = exchange(root, service, "status", "CATALOG_PREVIEW", *key)["entry"]
        listing = exchange(root, service, "discover", "CATALOG_PREVIEW")
        require(listing["entries"] == [status] and status["catalog_state"] == state
                and status["artifact"]["sha256"] == vector["wheel_sha256"]
                and status["installable"] is False, "discovery mismatch")
        if n == 1:
            exchange(root, service, "status", "LEGACY_LOCAL", *key, error="NOT_FOUND")
            result = exchange(root, service, "plan-preview", digest(raw), req)
            lock = result["lock"]
            require(digest(encode(lock)) == vector["lock_sha256"] == result["lock_sha256"]
                    and lock["installable"] is False and lock["grants_authority"] is False,
                    "external lock mismatch")
            print("LOCK", result["lock_sha256"], flush=True)
        else:
            exchange(root, service, "plan-preview", digest(raw), req, error="PLAN_REJECTED")
            exchange(root, service, "plan-preview", vector["views"][0]["sha256"], req, error="CATALOG_CHANGED")
        require(exchange(root, service, "jobs")["jobs"] == [], "unexpected job")
        print("CLI", state, digest(raw), flush=True)
    try:
        refresh(encode(vector["views"][0]["catalog"]), 4)
    except AdmissionError as exc:
        require(str(exc) == "CATALOG_CHECKPOINT_ROLLBACK", str(exc))
    else:
        raise RuntimeError("accepted stale snapshot")
    require(not JobJournal(engine, read_only=True).list(), "journal changed")
    print("INDEPENDENT_PREVIEW_PASS", *key, "rollback rejected, zero jobs", flush=True)


with tempfile.TemporaryDirectory() as work:
    run(Path(work))
