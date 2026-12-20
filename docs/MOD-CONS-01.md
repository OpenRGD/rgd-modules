# MOD-CONS-01 · Registry consolidation

20 December 2026 · Candidate source integration

The Registry owns release review, publisher trust, provenance, immutable
reservations and the catalog. The [Module Manager](https://github.com/OpenRGD/rgd-module-manager)
owns host discovery, planning, installation, receipts and software lifecycle.
The transfer keeps the deployed v0.1 reader and installation path available
for existing clients. A switch of installer requires separate acceptance.

## Source decisions

The first parent retains the chain below. The second parent preserves the
IMU proposal as historical evidence. Keep the original branches.

| Review | Exact revision | Integrated work |
|---|---|---|
| [#3](https://github.com/OpenRGD/rgd-modules/pull/3) | `8c50645b6fbc73d73a87a278bf2009fa83f3705d` | Deterministic index from reviewed descriptors |
| [#4](https://github.com/OpenRGD/rgd-modules/pull/4) | `40505297d09d327939d0ad61b2415ae76e5ffe2b` | [Proposal review](PUBLICATION_REVIEW_EXT_01B.md) |
| [#5](https://github.com/OpenRGD/rgd-modules/pull/5) | `04bdcd5e3aeaea56204534870ec3aa0d76556e37` | [Delegated trust and wheel inspection](PUBLICATION_TRUST_EXT_01B3.md) |
| [#6](https://github.com/OpenRGD/rgd-modules/pull/6) | `467a4569901caf85791e637335448ec2f314e7c6` | [Candidate ledger](RELEASE_LEDGER_EXT_01B3C.md) |
| [#7](https://github.com/OpenRGD/rgd-modules/pull/7) | `65b7385f31aecd2d6195d5eaa02d6a7277addbd9` | [Source and build review](BUILD_PROVENANCE_EXT_01B3D.md) |
| [#8](https://github.com/OpenRGD/rgd-modules/pull/8) | `30e01acb9346ec8fe754607346fcf757d86eed39` | [Authenticated catalog preview](RELEASE_ADMISSION_EXT_01B4.md) |

- **#2 · Historical design.** The [original IMU RFC](history/RFC-IMU-OBSERVATION-v0.1.md)
  retains the exact contents from `6554d0ff0cf4a04a6f10fda1ba3f6706dc63bdee`.
  Its repository and publisher assumptions date to October. The
  [current handoff](https://github.com/OpenRGD/rgd-modules/pull/2#issuecomment-7318284842)
  assigns implementation to RGD-IMU and physical acquisition to PERIPH.
  Use the shared wheel path for review. Keep the proposed identity outside
  the catalog pending source, licence, dependency and admission evidence.
- **#9 · Superseded, exclude from merge.** The subtree at
  [`37335627`](https://github.com/OpenRGD/rgd-modules/pull/9) and the
  [Manager import](https://github.com/OpenRGD/rgd-module-manager/commit/4e26d464ff26f7bbce8da10c6c14c93e6ed51bfd)
  share Git tree `9b6687ee77d579504d1d00ec6df880e746b54c21` with 18 files.
  The extra staging workflow stays on the historical branch.

## Compatibility with Core

The [integrated Core revision](https://github.com/OpenRGD/openrgd/commit/b06d556291883006d530590a12663059c510184e)
from #69 supplies all five contract packages used by the Registry reviews.
The historical workflows retain their original Core revisions. The
[combined workflow](../.github/workflows/core-compatibility.yml) runs the
six existing suites against the same integrated revision on Python 3.10
and 3.12 in ordinary and optimized modes. It checks the generated index
and verifies that the catalog and its runtime stay unchanged during tests.
Use an isolated environment with the direct dependencies in that workflow.

```bash
bash scripts/check_core_compatibility.sh /absolute/path/to/clean/openrgd
```

## Release decisions

The catalog and runtime retain the [v0.1 source](https://github.com/OpenRGD/rgd-modules/tree/0268b3748042d04fd3561553616388368881e04a).
Calibration 0.2.0 at `81700401e2fa6d370a86b6c1f5a48802bc5f1fc7` remains
the only entry. [Calibration 0.2.1](https://github.com/OpenRGD/rgd-modules/pull/8#issuecomment-7248990829)
needs independent review of its native Git/Cargo build and materials.

[Core R04](https://github.com/OpenRGD/openrgd/blob/b06d556291883006d530590a12663059c510184e/docs/reconciliation/core-cons-01/README.md#r04)
reproduces the passive Visual wheel from 24 blobs and two generated files.
The original whole-tree check still refuses that input. The projection
leaves publisher and builder qualification open. The result remains
`review_required`. A reservation or authenticated preview grants no
installation or activation. The next publication review must bind complete
materials, policy, artifact, receipt and current catalog disposition.
Retain evidence and coordinate durable publication and revocation before
using a snapshot for installation.
