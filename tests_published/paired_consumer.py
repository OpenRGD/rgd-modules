"""Run in an isolated interpreter on Manager #12 and Core's v0.1 consumer modules."""
from pathlib import Path
import sys

manager, core = map(Path, sys.argv[1:])
sys.path.insert(0, str(manager / "src"))
for name in ("module-publication", "release-ledger", "release-admission", "module-planning",
             "manager-service", "publication-trust", "build-provenance"):
    sys.path.append(str(core / "contracts" / name / "v0.1.0"))

from planning_fixture import fixture_host, fixture_policy, fixture_request
from proposal import digest, encode_proposal as encode, parse
from rgd_module_manager import acquisition, catalog


def save(path, raw):
    path.write_bytes(raw)
    path.chmod(0o600)


bundle = Path("bundle")
preview = parse((bundle / "catalog.json").read_bytes())
admission = preview["entries"][0]["admission"]
keys = [(admission["module_id"], admission["module_version"])]
pins = {name + "_sha256": digest((bundle / (name + ".json")).read_bytes())
        for name in ("root", "timestamp", "catalog")}
prefix = Path("prefix").absolute()
prefix.mkdir(mode=0o700)
config, request, lock = (Path(f"{name}.json").absolute() for name in ("config", "request", "lock"))
save(config, encode(dict(schema_version=catalog.CONFIG, grants_authority=False, **pins,
                         host=fixture_host(), policy=fixture_policy(keys, catalog_id=preview["catalog_id"],
                                                                 ledger_id=preview["ledger_id"]))))
save(request, encode(fixture_request(keys)))
with catalog.provision(prefix, config, bundle=bundle.absolute(), bootstrap=True) as ctx:
    save(lock, ctx["preview_session"].plan(host_raw=ctx["host_raw"], policy_raw=ctx["policy_raw"],
                                           request_raw=request.read_bytes()))
args = dict(prefix=prefix, config=config, request=request, lock=lock)
result = acquisition.acquire(**args, source=Path("inbox").absolute())
if (result["acquisition"] != "VERIFIED" or result["installation_eligibility"] != "HOLD"
        or any(result[k] is not False for k in ("publication_committed", "installable",
                                               "installation_performed", "grants_authority"))
        or result != acquisition.acquire(**args) or (prefix / "modules").exists()
        or {"published_release", "admission", "projected_build", "tools.release_ledger"} & set(sys.modules)):
    raise RuntimeError("Manager preview or acquisition boundary changed")
print("MANAGER_12 VERIFIED HOLD", result["releases"][0]["artifact"]["sha256"])
