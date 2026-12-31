# MOD-DIST-01D.4D · On-demand CLI reservation

**Offline reservation path verified. Cognition release remains on HOLD.**
[Core #100](https://github.com/OpenRGD/openrgd/blob/a1066436aec8e2efc3dc328261d2fb3052c77329/contracts/build-provenance/v0.3.0/ON_DEMAND_CLI.md)
defines the declaration and audited preview. Registry remains the only
candidate ledger writer. A candidate receipt records the first reservation
of one release key. It is never a publication receipt or permission to run.

## Source and evidence

| Input | Exact revision or SHA-256 |
| --- | --- |
| [Cognition #43](https://github.com/OpenRGD/rgd-cognition/pull/43#issuecomment-8238243554) | `c0a1f4aea9db3a890079e2c3b3014c50870d33ad` |
| Git tree | `f2447527452fb8e441817d56e071e44e9e2cfea0` |
| [Foundation artifact 18288185978](https://github.com/OpenRGD/rgd-cognition/actions/runs/52863668656/artifacts/18288185978) | 887,364 bytes, `9eff63fbbd68f2cd8355e14b155b0526d27c2f8c922885cf43b06f6d72649a4a` |
| Independent 57-file projection | `b4395b935742198c8892e283eabb1ff68de6264fd759648a5ae84c9e017bbd2d` |
| Hosted materials | `6eab606f50ef29e8e3a6a4e71a2a2d3546c28fc723565bd56eced2d3d0830dbe` |
| `rgd_cognition-0.1.0a1-py3-none-any.whl` | 268,884 bytes, `ee24d0b0d32dda5c3fa1a95da007abaaa03e8b12560a7a757941627706b3e742` |
| [Original lock](../tests_published/cognition-43-foundation.lock) | 707 bytes, `3980049dc0024fcb32edfc1fa4674e04b1181002e4dc744d3c2cb95da326a67f` |
| Target evidence | `31ee507de70c5347ffe1874e64e626c785ffff4759bb0152c3755969b93a1747` |
| Core writer | `a1066436aec8e2efc3dc328261d2fb3052c77329` |
| R04 and published pair | #93 `32fd3c2ac5d7766c9871ba10ed938806a41717f1`, #92 `a6829a7341213568519210a4ebfd3ae0a0f14f02` |
| [Manager #17](https://github.com/OpenRGD/rgd-module-manager/pull/17) | `06cf7e7976e820d025a095ea3e5fbc5beb52e1a1` |

The [hosted job](https://github.com/OpenRGD/rgd-cognition/actions/runs/52863668656/job/163651307600)
now passes. The previously blocked source check was fixed by the producer.
The wheel and dependency bytes match [D.4C](MOD-DIST-01D.4C.md). The new
commit, tree, projection and materials must be selected afresh. Acceptance
was repeated against the downloaded, hash-checked artifact and an independent
rebuild. The [Registry workflow](../.github/workflows/published-admission.yml)
reconstructs the report offline after obtaining the pinned inputs. Its
inventory includes the runner platform and can change the materials digest.
Do not sign it as a substitute for the producer job.

Scope is the Foundation base install on CPython 3.10.22, Linux x86-64,
glibc floor 2.17. Six dependency publisher attestations were verified,
including the statically reviewed native dependency. This does not certify
dependency build provenance. The Knowledge extra, models and live services
are out of scope.

## Owner protocol

Use the pinned writer and imports in the workflow. Retain the protected TUF
cache with a single writer, original archive, proof bytes, source repository,
independent reference wheel, policies, exact declarations, manifests for
all keys, receipts and a separate durable ledger checkpoint. Use only a
trusted, quiescent input directory. No producer files on the import path.

1. **Producer** explicitly designates the module ID, SemVer, roles, EXT kind,
   package and bytes. Use Core `cli_distribution.declare` or supply the
   equivalent manifest and single EXT. Keep the wheel unchanged.
   `rgd-cognition` maps to `rgd_cognition.__main__:main` as a standalone
   `console_scripts` command classified `on_demand`. No `rgd.commands`,
   port, service, launch command, permission or implicit startup.
2. **Builder owner** retains the original inputs and supplies the authorized
   D.4C DSSE and separate policy pin. For C.1, [checked_inputs](../tools/foundation_intake.py)
   returns the checked inputs, regenerated materials, target with proofs
   and dependency pins. The diagnostic command from D.4C still exits 3
   on a valid HOLD and 2 on invalid evidence. It never writes a reservation.
3. **Publisher and reviewer** independently compare the output of Core
   `prepare(manifest_raw, descriptor_bytes, wheel, materials_raw)`.
   Retain the proposal, binding and an independent exact binding pin.
   Review the D.4B owner policy for one target with `base_policy_sha256`
   equal to the canonical D.4C signed review digest. Retain its own pin.
   [review_cli](../tools/cli_reservation.py) replays the builder statement,
   independent rebuild, lock, publisher proofs and legacy-key check. It
   produces the direct review and build-review bytes for the Registry.
4. **TUF owners** sign all four commitments in one consistent metadata
   view. The proposal and mapping must both belong to the same direct
   terminating publisher delegation. A top-level substitute is rejected.

| Role | Path | Bytes |
| --- | --- | --- |
| `publisher-<namespace>` | `proposals/<module>/<version>.json` | canonical proposal |
| same publisher | `proposals/<module>/cli-<version>.json` | `openrgd.on-demand-cli.v0.1-candidate` |
| Registry targets | `reviews/<module>/<version>.json` | `RegistryReviewTarget` committing the binding |
| Registry targets | `build-reviews/<module>/<version>.json` | `openrgd.on-demand-cli-review.v0.1-candidate` |

5. **Registry** selects the exact release, namespace, binding, builder policy,
   owner policy and timestamp pins in `Selection`. Call `reserve_cli` with
   original evidence, prior manifests, the current checkpoint and the existing
   `RESERVE_CANDIDATE` request. The transaction verifies evidence, checks
   builder key separation against the refreshed view and projects a prospective
   receipt with Core before insert. A failed refresh or later check can
   advance the private trust cache. Keep that cache. The ledger remains
   unchanged on rejection.
6. **Recovery** retains the new manifest and checkpoint. Reopen the same
   `CandidateLedger` with the retained minimum checkpoint. An exact retry
   with the original inputs returns only the original receipt. Use
   `lookup_receipt` and `current` separately when inputs are unavailable.
   Withdrawals and revocations retain their tombstones. Project the complete
   manifest set, including prior formats, through the existing outbox.
   Re-authenticate the signed preview and published catalog together.
7. **Manager** consumes the unchanged pair. The [process test](../tests_published/cli_consumer.py)
   bootstraps Manager #17 and reopens it after removing the initial bundle.
   The reservation remains visible with no publication receipt, no published
   selection and installation eligibility HOLD. The historical Manager #12
   projected wheel readback is preserved.

## Decision and handoff

The [integration tests](../tests_published/reservation.py) use disposable
keys and `org.example.cli` in temporary storage. They cover concurrent retry,
proof substitution, role reuse, missing or stale authority, mixed ledgers,
startup recovery, withdrawal, revocation and denial of the legacy publication
path. No public catalog entry or operational reservation was created.

Cognition still labels the package `CANDIDATE_ONLY`. The producer owns the
release designation and declaration. The builder owner must supply the
authorized statement. Publisher and Registry owners then review and sign
the four exact targets. Do not equate the passing C.1 workflow or an
installed-wheel receipt with those decisions. A later publication gate
must explicitly support re-verification of this profile with a fresh
independent approval. Isolated installation, execution and activation remain
separate. No change to Cognition or Manager source is needed for this review.
