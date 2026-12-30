# MOD-DIST-01D.4C · First producer release review

**Decision for Cognition Foundation — HOLD for release.** Static comparison
passed locally. The candidate is the on-demand CLI at [Cognition #43](https://github.com/OpenRGD/rgd-cognition/pull/43#issuecomment-8237177112).
It remains outside the public index and the signed ledger. Knowledge, its
Core wheel, model assets, provider execution and supervised services are
outside this decision.

| Input | Exact review value |
| --- | --- |
| [Source](https://github.com/OpenRGD/rgd-cognition/tree/e05e3dc6766ea2c68d8de6b951859485f1b13d84) | `e05e3dc6766ea2c68d8de6b951859485f1b13d84` |
| Git tree | `81b496907f64523a0e35fce5e5a31cd359f938f1` |
| [Core #99](https://github.com/OpenRGD/openrgd/tree/02bd19f56d0244f942b43afa643cba6525296631/contracts/build-provenance/v0.3.0) | `02bd19f56d0244f942b43afa643cba6525296631` |
| [R04](https://github.com/OpenRGD/openrgd/tree/32fd3c2ac5d7766c9871ba10ed938806a41717f1/contracts/source-projection/v0.3.0) | `32fd3c2ac5d7766c9871ba10ed938806a41717f1` |
| CPython target | 3.10.22, Linux x86-64, CPython ABI cp310, glibc floor 2.17 |
| 57 selected inputs | `sha256:bc1b574f9365355aa47c4a704fa2ff478eab70dc92ee836f72418a1fd5bde1e2` |
| `rgd_cognition-0.1.0a1-py3-none-any.whl` | 268,884 bytes, `sha256:ee24d0b0d32dda5c3fa1a95da007abaaa03e8b12560a7a757941627706b3e742` |
| [Root plus six dependencies](../tests_published/cognition-43-foundation.lock) | `sha256:3980049dc0024fcb32edfc1fa4674e04b1181002e4dc744d3c2cb95da326a67f` |
| D.4A evidence | `sha256:31ee507de70c5347ffe1874e64e626c785ffff4759bb0152c3755969b93a1747` |

## How to replay the handoff

The [existing CI](../.github/workflows/published-admission.yml) pins Core #92,
#93, #99, Manager #12 for historical readback, PERIPH and the exact C.1
revision. It uses [the existing preparation step](../tests_published/prepare_producers.sh)
to replay the producer build in a Python 3.10.22 builder and run Cognition's
own `tools/cog_c1_lock.py`. The 3.12 reviewer rebuilds independently from the
selected Git inputs. Setuptools emits a schema namespace warning. The exact
seven JSON files, 14 named modules, subpackages, license, entry point and
wheel inventory match. All six dependency publisher attestations verify
with [D.4B](MOD-DIST-01D.4B.md), including the native rpds-py wheel.
No root signer or successful hosted run is inferred from this replay.

Use the 3.12 review environment and `PYTHONPATH` in the workflow. Retain
the actual C.1 `c1-wheel-and-lock-foundation` report when available. Choose
the Git checkout, source revision, rebuild, build tool archives, public
proofs and any trusted builder policy independently. Keep the staging area
private and immutable for the review. Pass an already extracted report.
The [intake](../tools/foundation_intake.py) never downloads or extracts it.

```bash
python -B -m tools.foundation_intake \
  --repo "$cognition" --report "$report" --tools "$tools" \
  --reference "$reference/rgd_cognition-0.1.0a1-py3-none-any.whl" \
  --proofs "$proofs"
```

The report must include the exact `source-commit.txt`, `source-tree.txt`,
`build-wheel-sha256.txt`, `requirements.lock`, `wheel-inventory.json` and
`wheelhouse/`. Installed-distribution and local-status receipts remain with
Cognition and confer no approval. The tools directory contains exactly the
two original setuptools and wheel archives. The proof directory contains
the pinned public objects named `<original-wheel>.json`. The CLI writes
canonical review JSON and returns 3 for a reviewed candidate on HOLD.
Exit 2 rejects the evidence and emits no success report.

For a signed review add `--builder POLICY PIN DSSE TUF_CACHE NAMESPACE`.
The [Core statement](https://github.com/OpenRGD/openrgd/blob/02bd19f56d0244f942b43afa643cba6525296631/contracts/build-provenance/v0.3.0/producer_build.py)
uses the canonical materials returned by the independent review. The handoff
is the canonical object mapping the five exact build report filenames to
the SHA-256 digests of their original bytes. Host-specific inventory fields
can change the materials digest. Review the actual report before selecting
the authorized builder and policy digest. Never reuse a local digest for a
different run. The signature binds all four subjects, exact target, materials
and invocation. Use the existing protected, current TUF cache and delegated
publisher namespace for key separation. The candidate dependency policy
commits the signed build review through D.4B's base policy digest. Its digest
has no approval effect. Invalid builder inputs cannot fall back to unsigned
review. [Conformance tests](../tests_published/foundation.py) use disposable
keys only and reject reuse of another release reservation.

## What must change for a real release

1. **Cognition and builder owner** retain the successful hosted C.1 evidence,
   designate release bytes and a release identity, confirm the standalone
   CLI contract and supply an independently authorized build statement.
   The current package explicitly says `CANDIDATE_ONLY`. Its Python version
   is not an assigned OpenRGD release key.
2. **Core and Registry** review a supported CLI mapping with the producer.
   This wheel has `console_scripts` and no embedded EXT manifest or
   `rgd.commands` entry. The current whole-tree and passive reservation
   profiles require a different package shape. Never relabel the CLI or
   fabricate a descriptor. A changed artifact needs fresh exact evidence.
3. **Registry** requires the authenticated delegated proposal, independent
   Registry review, eligible reservation and fresh TUF approval in the
   [existing ledger](MOD-DIST-01D.1.md). This intake creates none of these.
4. **Manager** consumes the authenticated pair only after publication. Its
   [current review](https://github.com/OpenRGD/rgd-module-manager/tree/06cf7e7976e820d025a095ea3e5fbc5beb52e1a1)
   still requires isolated-environment acceptance and an explicitly authorized
   operation. No new installer, receipt, runtime launch or activation path.
