# MOD-DIST-01 · Universal Software Distribution & Python Service Admission Review

29 December 2026 · Registry and Manager review · Candidate design only

**ACCEPT** the shared distribution path and separate ownership of resource lifecycle.
**CHANGE** the artifact, provenance, admission and host checks before introducing a
service profile. **HOLD** PERIPH registration, installation and activation. Proceed
with an offline contract review using a passive control. No owner sign-off is
inferred from CI. This document and the tests define no wire format or authority.

A software release can support several execution forms. A service describes the
way one entry point is used. It cannot determine which bytes to fetch, what to
install or who can start it. The same Python wheel here supplies a broker and a
control program. Neither command belongs to the existing command plugin profile.

## Reviewed inputs

| Source | Commit | Evidence |
|---|---|---|
| Registry main | `ceea2c90ab5d8511e1d54724f7056b7c84a5a52f` | [Combined checks](https://github.com/OpenRGD/rgd-modules/actions/runs/50684062596) and [legacy CI](https://github.com/OpenRGD/rgd-modules/actions/runs/50684062582) |
| Manager main | `81839a48a9943288db1c515ff9301867b09fda79` | [CI](https://github.com/OpenRGD/rgd-module-manager/actions/runs/51461367495) and [install ABI](https://github.com/OpenRGD/rgd-module-manager/blob/81839a48a9943288db1c515ff9301867b09fda79/docs/EXT-01C6.md) |
| Core main | `f658019b4c2a31b56303629ac1ae46762e68553c` | [CI](https://github.com/OpenRGD/openrgd/actions/runs/50922124686), [R04](https://github.com/OpenRGD/openrgd/blob/f658019b4c2a31b56303629ac1ae46762e68553c/docs/reconciliation/core-cons-01/README.md#r04) and [R08](https://github.com/OpenRGD/openrgd/blob/f658019b4c2a31b56303629ac1ae46762e68553c/docs/reconciliation/core-cons-01/README.md#r08) |
| PERIPH main | `7741790b65da1ebbd3ee1127162ab98bc89e4300` | [Distribution job](https://github.com/OpenRGD/rgd-periph/actions/runs/51464598389/job/159038235678), [producer scope](https://github.com/OpenRGD/rgd-periph/blob/7741790b65da1ebbd3ee1127162ab98bc89e4300/docs/DISTRIBUTION.md) and [local manifest](https://github.com/OpenRGD/rgd-periph/blob/7741790b65da1ebbd3ee1127162ab98bc89e4300/packaging/module-manifest.candidate.json) |

The [review replay](../tests_distribution/replay.py) uses the three external
main pins above. The following comparisons are separate observations on draft
sources. They do not stack those branches, change consumer pins or transfer
acceptance from one revision to another.

- Manager [#9](https://github.com/OpenRGD/rgd-module-manager/pull/9#issuecomment-8027612097)
  `a9e43260151330b3ca5e742a18aef67e8f91ce30` and
  [#10](https://github.com/OpenRGD/rgd-module-manager/blob/ad995a0d1ec3681d185ced4aa0735e6477524b30/docs/PERIPH-E3C4C-MOD.md)
  `ad995a0d1ec3681d185ced4aa0735e6477524b30` match main on `contracts/manager-install`,
  `operation_contract.py`, `installation.py`, `native_legacy.py`, discovery, planning
  and preview readers. The identity lab and transport changes are independent.
  Retain both drafts. Current holder, appointment, denial and operator questions
  remain with [Core and the identity owners](https://github.com/OpenRGD/openrgd/issues/86).
- Core [#87](https://github.com/OpenRGD/openrgd/pull/87) `77b433617e662402c4b16c1734f73ee9223f69f3`,
  [#88](https://github.com/OpenRGD/openrgd/pull/88) `627d19faa3fa590a905f10be482a66cff9dfc843`
  and [#89](https://github.com/OpenRGD/openrgd/pull/89) `bcbb8503467e3afafc57ca51e074580c5febca77`
  match main and Registry's integrated Core `b06d556291883006d530590a12663059c510184e`
  on the eight [EXT packages](https://github.com/OpenRGD/openrgd/blob/f658019b4c2a31b56303629ac1ae46762e68553c/docs/reconciliation/core-cons-01/ext-integration.md),
  `source-projection` and the historical extension contract tree. The offline
  continuity experiment covers a bounded diagnostic. It supplies no offline install grant.
- PERIPH [#14](https://github.com/OpenRGD/rgd-periph/pull/14) `6f538fe0ae1d18c91bdb8da71d6c98c10a1079b4`,
  [#15](https://github.com/OpenRGD/rgd-periph/pull/15) `3d8e46d49bd06ae7731cc38334e193a6aa1affc9`,
  [#16](https://github.com/OpenRGD/rgd-periph/pull/16) `9fe777ca3f9988c6dfad0cbe51088e2b8da3170e`
  and [#17](https://github.com/OpenRGD/rgd-periph/pull/17) `0cc9163d7db2eef34a7ba4604122490d2b6f987a`
  match main on packaging, `services/peripheral-manager`, contracts, provenance,
  licence, `crates/periph-core`, Cargo lock and both Python locks. Preserve the
  [HW-R08 disposition](https://github.com/OpenRGD/rgd-periph/issues/2#issuecomment-8166806387).
  The security labs make no change to the wheel. No shared transport extraction is needed.

## Where the existing paths stop

| Layer | Reuse | Decision for this case |
|---|---|---|
| Core vocabulary v0.1.0 | Release key, role facets, separate execution form and activation mode per entry point | `org.openrgd.periph@0.1.0-alpha.1` is representable. `rgd-periph-host==0.1.0a1` is a package identifier. Preserve both exact spellings. Consider `interpreted_module` with `supervised_service` for broker and `on_demand` for control. These are possible classifications only. |
| [Legacy catalog](../registry/index.json) and [adapter](../rgd_registry/core.py) | Keep the sole Calibration 0.2.0 entry, source `81700401e2fa6d370a86b6c1f5a48802bc5f1fc7`, pinned Git/Cargo binary and read compatibility | The prerelease version and distribution kind each fail separately. A fake Cargo binary, renamed version or new service field in v0.1 would break this boundary. CAL 0.2.1 needs its separate native review. |
| Core module-publication and [Registry review](PUBLICATION_REVIEW_EXT_01B.md) | Producer descriptors, slot commitments and explicit same-key conflict | Slots already describe Python wheels, native binaries and libraries, models and data bundles. A source archive has no slot kind here. The local PERIPH manifest fails `MANIFEST_SHAPE`. Mapping historical `implementation.kind=service` to a wheel fails `ARTIFACT_KIND_MAPPING_UNSUPPORTED`. |
| [Trust](PUBLICATION_TRUST_EXT_01B3.md) and [Core wheel inspection](https://github.com/OpenRGD/openrgd/blob/f658019b4c2a31b56303629ac1ae46762e68553c/contracts/publication-trust/v0.1.0/wheel_inspection.py) | Delegated publisher and independent reviewer, bounded archive reader, headers and exact RECORD | The full profile requires one wheel, one `rgd.commands` facade, embedded manifest and descriptors. PERIPH has two `console_scripts` and no embedded module manifest. Parsing its ZIP and checking RECORD are partial results. A separate synthetic declaration without a facade reaches `UNSUPPORTED_ARTIFACT_PROFILE`. |
| [Build provenance](BUILD_PROVENANCE_EXT_01B3D.md) | Exact Git objects and reviewed recipe, pinned builder policy and attestation | The unmodified whole-tree reader returns `SOURCE_ENTRY_LIMIT` on PERIPH main (160 entries, limit 128). It cannot explain staging and generated files by raising that bound. The [R04 projection](https://github.com/OpenRGD/openrgd/blob/f658019b4c2a31b56303629ac1ae46762e68553c/contracts/source-projection/v0.1.0/README.md) is pinned to passive Visual. Reuse its method under separate review. |
| [Ledger](RELEASE_LEDGER_EXT_01B3C.md) and [admission preview](RELEASE_ADMISSION_EXT_01B4.md) | Exclusive release reservation, dispositions, tombstones, as-of catalog and exact selector | The preview projects one wheel. A reservation, inspection or preview cannot authorize installation. Require durable publication, independent trust, current disposition and recoverable catalog checkpoint before install eligibility. |
| [Manager planning](https://github.com/OpenRGD/rgd-module-manager/blob/81839a48a9943288db1c515ff9301867b09fda79/src/rgd_module_manager/planning.py) | Exact OpenRGD dependency graph, host and policy commitments | Matching `py3-none-any` can produce a preview lock on Python 3.10 or aarch64. The synthetic control keeps `package_dependencies_resolved`, `host_compatibility_verified`, `installable` and `grants_authority` false. Preserve these semantics. |
| Manager install 0.1.0 | One InstallationEngine, one JobJournal, one prefix owner and verified receipts | `openrgd-install/1` permits only the qualified Calibration release, `LEGACY_LOCAL` and `source_only` or `build`. The preview lock is invalid as an installation request. Adding a wheel mode alone would leave the grant, policy, verification, receipt and recovery incomplete. |

Keep OCI images, firmware and other unsupported formats outside the initial
qualification. A declared artifact slot alone confers no implementation support.
Keep dependency, composition, startup, data flow and authority decisions separate.

## PERIPH artifact evidence

The exact producer [build script](https://github.com/OpenRGD/rgd-periph/blob/7741790b65da1ebbd3ee1127162ab98bc89e4300/packaging/build_host_wheel.py)
ran offline on CPython 3.12.16 with setuptools 80.9.0, wheel 0.45.1 and packaging
25.0. Two builds of main, one of #16 and one of #17 yielded the same
`rgd_periph_host-0.1.0a1-py3-none-any.whl` (24,684 bytes).
The main and [#17 distribution job](https://github.com/OpenRGD/rgd-periph/actions/runs/51767100688/job/160035533959)
logs report that wheel hash too. The latter job checked out a PR merge revision
`cef046e7cbef40f68f9a769d72569e4e2c8ea3a1`. The local archive observations use
the actual heads. CI bundle digests and wheel digests have different subjects.

| Material | Observed SHA-256 |
|---|---|
| Wheel | `29f6f3b8bd0f2b87d511a825634aa0fb928e32ac45ab3af81cae95e3cff37acd` |
| Source archive, main | `a3b08f8c8a7032d1332f314b59d52eb828043f3ff86645924c128c2eb385bb48` |
| Source archive, #16 | `fe34fdbafac4bb36a74e4594bf1e29975d71385bfaa1de55b2a6278f43b9e4aa` |
| Source archive, #17 | `2e67f539e88ad8db9838264efb47fdbc7e94dfeb4b3790b47396d19ae866f5b0` |
| Local candidate manifest | `9ed168f5d825db1476a3869eca8f29a3e9d7d127cf8e8959bec01810f6f378c8` |
| Host requirements lock | `3d7fa74980dfec84855edc46fffa39c240f50afa87f53686aae8ff6558901e84` |
| Cargo.lock | `94ebf65db672c7d1f9a6c697f4c0ac5dddfe5a219fa9c8510ce8b48fe9615ab8` |

Identical wheel bytes do not identify the source commit. Preserve all three
observations as review evidence. Select one reviewed source revision and exact
materials before reservation. A changed source claim under the same release key
already conflicts in Core's synthetic proposal comparison. No release was reserved.

- All 18 archive members pass the Core RECORD check. Four Python files and seven
  schemas match source bytes. The generated initializer and licence match too.
  Setuptools warns that `rgd_periph_host.schemas` is absent from `packages`.
  The seven resources are present as package data. PERIPH should settle the
  package layout and reproduce the reviewed recipe again after any change.
- The two targets are `rgd_periph_host.host_broker:entrypoint` and
  `rgd_periph_host.control_cli:entrypoint`. Static inspection found both functions.
  The wheel contains no Rust executable. Keep `rgd-periph-core` and its locked
  Rust inputs under separate source review. No Rust build belongs to this install.
- `Requires-Python` is `>=3.12,<3.13`. The manifest's reviewed target is Linux
  x86_64 on CPython 3.12. Both CI logs list the same eight dependency filenames
  and hashes. All eight name, version and digest tuples match the runtime lock.
  Two requirements are direct. `rpds-py==2026.9.1` selects a CPython 3.12
  manylinux x86_64 wheel. The [3.10 source lab](https://github.com/OpenRGD/rgd-periph/blob/7741790b65da1ebbd3ee1127162ab98bc89e4300/docs/PYTHON310-LAB.md)
  changes this dependency to 0.30.0. Reject implicit downgrade, architecture
  substitution or a broader target inferred from the top-level wheel tag.
  This review compared CI observations without downloading dependency payloads.
- Build tools are version-pinned. Independent builder qualification, complete
  material evidence and a durable publisher-approved release remain open.

## Minimum successor and acceptance gates

These are proposed responsibilities. The owners should version the affected
contracts together before implementation. Keep today's closed schemas and
negative results as controls. Never infer a new profile from filenames.

| Gate and owner | Required evidence | Refuse or stop on |
|---|---|---|
| 1 · Core EXT and producer | Reuse the release envelope and artifact slots. Bind profile version, entry point name, group, target, execution form, expected package root, embedded or independently bound descriptors and declared interfaces. Keep the source archive as a provenance material for the first wheel-only install. If independently distributed, give it explicit typed identity in the reviewed release. | Unknown kind or version, service treated as a format, invented ports, extra script or entry point, hidden startup or package hooks |
| 2 · Producer and Core | Supply an exact source projection with path, mode, Git object, size, hash and destination. Cover generated initializer, schema selection, licence, packaging inputs, recipe, complete build materials and toolchain. Independently rebuild and inspect the archive and attest the reviewed inputs and output. | Missing or additional materials, ambiguous paths, altered bytes or metadata even with a recomputed RECORD, unreviewed generators, dependency or builder substitution |
| 3 · Registry | Bind delegated publisher, independent review, provenance, immutable release and selected artifact set to one catalog state. Cover exact lengths and hashes for the wheel, source, lock and every dependency, including typed platform selectors. Prove durable publication, current disposition, withdrawal, revocation and monotonic recovery using the existing ledger and trust path. | Reusing a key with changed source or bytes, conflicting publisher, incomplete receipt, stale or unverifiable view, rewind, failed refresh or revoked selection |
| 4 · Manager planning | Create a separately negotiated installable plan only for an admitted release. Bind host, interpreter ABI, OS, architecture, compatible tags, native runtime requirements, exact offline dependency closure, entry points, isolation, destination, policy and current catalog evidence. Verify dependency metadata from the actual supplied wheels. | Missing or unexpected wheels, incomplete transitive closure, incompatible native dependency, online resolution, source fallback, changing host, moving version or alternate provider |
| 5 · Manager approval and commit | Bind an independent current operator to the exact operation, target, plan digest, scope and expiry. Recheck before effects. Prefer verified prebuilt wheels only in the first profile. Any executable build needs separate explicit consent and isolation. Submit idempotently and run explicitly. Stage into an isolated versioned prefix, verify all files and wrappers, commit atomically, read back a receipt with plan, release, environment, dependency and installed inventory commitments. | Service self-approval, replay with changed digest, lost authority, expired review, missing build consent, competing writer, overwrite, path injection, post-install execution or unexpected changes |
| 6 · Manager recovery | Reuse the original job, journal, locks and receipts. Test interruption before and after commit, missing ACK, cancellation, revocation, tamper detection and explicit rollback. Recover by authorized job and receipt reads even when the transient review is gone. Keep terminal evidence distinct from permission to perform new work. | Uncertain outcome triggers investigation without automatic retry, reinstallation or resume. A missing or mismatched receipt cannot prove success. Do not mix the existing quiescent reader and writer on one prefix. |
| 7 · PERIPH and specialists | Separately review process isolation and explicit service admission. Bind the verified software receipt and entry point to the approved resource revision, host, current identity, conflict group, endpoint generation, recovery state and lease. PERIPH owns exclusive acquisition, revocation and lifecycle. Specialist owners control effects. | Startup during installation, stale binding, hotplug without re-admission, conflicting unit, missing authority, device fallback or automatic acquisition |

Console, CLI and OS consume Manager projections. They may present an exact
plan and request a decision. A service identity cannot stand in for the
independent operator. Keep secrets, allowlists, live approvals, private selectors
and hardware bindings outside portable packages. No second installer, catalog,
journal, IAM, resource broker or supervisor is proposed.

**Next review · MOD-DIST-01A.** Ask Core EXT to disposition a versioned
source projection and entry point mapping against passive Visual first and
PERIPH as the service counterexample. Registry can then test review-only
publication and negative evidence for both. Manager should demonstrate a
passive exact installation, restart and rollback before any service admission.
Keep PERIPH HW-01B design independent. No live operation follows from this review.

## Reproduction

Use clean local checkouts at the three external main commits in the table,
a trusted non-root Linux environment, and the test dependencies in the
[review workflow](../.github/workflows/distribution-review.yml). The producer
build runs in normal mode. Only the prebuilt wheel is read during both review
passes. The static checks do not invoke its scripts or install the package.

```bash
set -euo pipefail
export PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
work="$(mktemp -d)"
python -IB .upstream/periph/packaging/build_host_wheel.py --output "$work"
for mode in -IB -IBO; do
  python "$mode" tests_distribution/replay.py .upstream/core .upstream/manager \
    .upstream/periph "$work"/*.whl
done
git -C .upstream/periph archive --format=tar --prefix=rgd-periph-0.1.0-alpha.1/ HEAD \
  | gzip -n -9 | sha256sum
```

For the additional archive comparisons run the last command against each
draft checkout. The cross-repository replay covers main only. Run the existing
[Registry suites](MOD-CONS-01.md) separately at their own integrated Core pin.
