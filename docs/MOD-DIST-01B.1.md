# MOD-DIST-01B.1 · Projected build provenance and authenticated preview

29 December 2026 · Offline candidate · Owner review pending

**ACCEPT for offline conformance** of `passive-command-1` through an
authenticated Manager preview and an advisory lock. **HOLD** production
publisher and builder enrollment, live reservation, publication, installation,
service admission and activation.

## Author experience

Keep [the same two files](https://github.com/OpenRGD/openrgd/blob/1d1dd2f4a8a3e9f28ada90943232cae03de122db/contracts/source-projection/v0.2.0/README.md).
Commit `pyproject.toml` and `module.py`. Use the existing Core author tool
for staging. The publisher submits the projection, wheel and proposal.
A separate builder signs the exact inputs and output. Registry supplies
its own Git store, policy, rebuild and trust state. A module author never
needs to maintain a second manifest, edit the catalog, or hold Registry
keys. No new fields enter the Manager request.

## Reuse and scope

[Core EXT reconciliation](https://github.com/OpenRGD/openrgd/blob/1d1dd2f4a8a3e9f28ada90943232cae03de122db/docs/reconciliation/core-cons-01/ext-integration.md)
already connects eight contracts. Keep their proposal, publisher delegation,
review, ledger, receipt, authenticated catalog, discovery and planning. The
gap was specific to generated files absent from the source commit.

| Boundary | Disposition |
| --- | --- |
| [Core #90 build-provenance v0.2.0](https://github.com/OpenRGD/openrgd/blob/1d1dd2f4a8a3e9f28ada90943232cae03de122db/contracts/build-provenance/v0.2.0/README.md) | Reuse restricted DSSE and in-toto verification. Commit the exact projection and wheel as two subjects. Reconcile Git, the seven staged files, generator sources and packaging archives. Preserve the v0.1 whole-tree verifier and reject cross-profile conversions. |
| [Read-only intake](MOD-DIST-01B.md) | Keep source matching and signed review separate. Neither result can be submitted as authorization. |
| [Reservation](../tools/projected_reservation.py) | Explicit owner request only. Repeat verification within the existing ledger transaction. Reuse [builder key separation](../tools/provenance_ledger_authority.py) for both profiles. |
| [Projection](../tools/project_catalog.py) | The Core writer validates the distinct evidence context and binds the previous checkpoint and original receipt. Keep the current withdrawal or revocation and the unchanged catalog v0.1. |
| [Manager main](https://github.com/OpenRGD/rgd-module-manager/tree/81839a48a9943288db1c515ff9301867b09fda79/src/rgd_module_manager) | Refresh the signed preview, check exact artifact bytes and plan against local policy. No reader change, private ledger access, provider import, operation approval or install. |

## Trusted operator inputs and single-writer rules

1. Select the [01B inputs](MOD-DIST-01B.md#authenticated-review) outside
   the submission. Also provision canonical builder policy bytes and the
   pinned packaging wheel archives. Protect the reference build separately.
   Preserve these inputs, signed envelope, metadata and source mapping
   outside the ledger for re-verification. The ledger records commitments.
2. Require the existing publisher proposal and direct Registry review
   and projection targets. Verify the signed build independently. Require
   a direct Registry target at `build-reviews/<module_id>/<module_version>.json`
   in the same authenticated top-level metadata. It covers the exact
   canonical v0.2 provenance report by length and digest. A different valid
   invocation needs its own review. The builder key material must differ
   from the publisher and all four top-level roles.
3. Call `reserve_projected` only with an owner-provisioned ledger, cache and
   exact pre-event checkpoint. A changed checkpoint, invalid proof or missing
   target aborts the transaction. A successful trust refresh may advance
   the protected cache even on refusal. Recover using that cache. Never
   reset bootstrap to replay an older view. One local writer controls the
   cache and ledger. They have separate persistence and recovery semantics.
4. An exact retry returns the original receipt. It checks the original
   retained proof commitments and does not reauthorize or refresh trust.
   If the original inputs are unavailable use the ledger receipt lookup.
   For current status reopen at the retained checkpoint, audit, project all
   keys including tombstones, then obtain a separately signed preview.
   Preserve the latest accepted preview bytes before planning. An old lock
   is never a substitute for a fresh read.

## Acceptance and limits

[Offline replay](../tests_projected/replay.py) uses the [pinned CI inputs](../.github/workflows/projected-admission.yml)
and [reproduction commands](MOD-DIST-01B.md#reproduction-and-compatibility).
The source, build and trust fixtures use separate temporary directories
and ephemeral keys on one runner. The module raises if imported. Each
installation catalog and runtime tree must stay unchanged.

| Check | Expected result |
| --- | --- |
| Independently rebuilt example and matching DSSE, TUF and checkpoint | One candidate receipt. Manager verifies the wheel and recomputes the lock. The operation ABI rejects this lock as an install plan. |
| Invalid builder evidence, shared role key, substituted tool, stale ledger view, missing or different build target | No new event. Preserve any trust cache advancement. |
| Mixed evidence version, altered commitments or invalid retained trust data | Reject projection even with a recomputed receipt. |
| Expired, delegated-only, incomplete or incorrectly signed catalog | Deny preview. |
| Withdrawal, revocation, restart, original retry, newer signature over stale catalog | Preserve the receipt and terminal status. Reject planning and rollback. |
| Whole-tree reference, Visual R04, PERIPH | Preserve existing whole-tree positive control, historical Visual replay and PERIPH exclusion. |

Only the fixed passive recipe qualifies. The evidence covers the declared
build inputs. It does not demonstrate independent organizations, the actual
execution environment, complete dependency closure, hermeticity, a SLSA
level, host suitability, current builder revocation or live key custody.
Before any production use, owners must qualify policy distribution,
rotation, revocation, evidence retention, isolated builders and recovery.
The Manager alone owns install, journal and operational receipts. PERIPH
owns hardware resource admission and lifecycle.
