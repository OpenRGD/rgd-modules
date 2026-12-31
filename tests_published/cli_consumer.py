"""Stock Manager #17. Bootstrap then reopen in a second isolated process without the bundle."""
from pathlib import Path
import sys

manager, core = map(Path, sys.argv[1:3])
sys.path.insert(0, str(manager / "src"))
for name in ("module-publication", "release-ledger", "release-admission", "module-planning",
             "manager-service", "publication-trust", "build-provenance"):
    sys.path.append(str(core / "contracts" / name / "v0.1.0"))
sys.path.append(str(core / "contracts/release-admission/v0.2.0"))

from planning_fixture import fixture_host, fixture_policy
from proposal import digest, encode_proposal as encode, parse
from rgd_module_manager import catalog, publications

prefix = Path("prefix").absolute()
config = Path("config.json").absolute()
if sys.argv[3] == "bootstrap":
    bundle = Path("bundle").absolute()
    preview = parse((bundle / "catalog.json").read_bytes())
    entry, = preview["entries"]
    keys = [(entry["admission"]["module_id"], entry["admission"]["module_version"])]
    pins = {name + "_sha256": digest((bundle / (name + ".json")).read_bytes())
            for name in ("root", "timestamp", "catalog", "published")}
    prefix.mkdir(mode=0o700)
    config.write_bytes(encode(dict(schema_version=catalog.PAIRED_CONFIG, grants_authority=False, **pins,
                             host=fixture_host(), policy=fixture_policy(keys, catalog_id=preview["catalog_id"],
                                                                       ledger_id=preview["ledger_id"]))))
    config.chmod(0o600)
    with catalog.provision(prefix, config, bundle=bundle, bootstrap=True) as ctx:
        if ctx["preview_session"].receipt_digests():
            raise RuntimeError("Unexpected publication")
result = publications.inspect(prefix=prefix, config=config)
row, = result["entries"]
if (row["catalog_state"] != "RESERVED_CANDIDATE" or row["selectable_as_published"] is not False
        or row["publication_receipt_sha256"] is not None or result["installation_eligibility"] != "HOLD"
        or result["installable"] or result["grants_authority"] or (prefix / "modules").exists()
        or {"admission", "tools.release_ledger", "rgd_cognition", "cli_distribution"} & set(sys.modules)):
    raise RuntimeError("Changed reservation boundary")
print("MANAGER_17", sys.argv[3], row["catalog_state"], result["installation_eligibility"])
