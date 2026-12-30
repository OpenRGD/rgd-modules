# MOD-DIST-01D.1 · Registry admission of published releases

**Offline candidate for reviewed Python wheels.** This is a private Registry
decision and an authenticated catalog handoff. The live index, installed
software, Manager journal and runtime remain outside this path.

| Component | Input |
| --- | --- |
| [Core #92](https://github.com/OpenRGD/openrgd/blob/a6829a7341213568519210a4ebfd3ae0a0f14f02/contracts/release-admission/v0.2.0/README.md) | `a6829a7341213568519210a4ebfd3ae0a0f14f02` · release-admission v0.2.0 |
| [Registry #12](https://github.com/OpenRGD/rgd-modules/pull/12) | `bf649b1ef93639019f19882a556bcfb5c5031ca4` · immutable reservation and review preview |
| [Manager #12](https://github.com/OpenRGD/rgd-module-manager/pull/12) | `227b19719f72ebdc485ffe4bdfee38da1dc689af` · v0.1 acquisition and installation HOLD |

Core [R04](https://github.com/OpenRGD/openrgd/blob/fba5392fd46af66deceb0934bb6411bb4031ee8d/docs/reconciliation/core-cons-02/README.md)
preserves the reviewed source families. The existing projected intake still pins
Core #90. This additive consumer test uses Core #92's v0.1 reader modules and
the existing Manager digest check for the v0.2 provenance schema. No change to
the Manager's own pins, command set, planning lock or catalog format.

## Owner procedure

Use a private, bounded, dedicated [candidate ledger](../tools/release_ledger.py)
with approved provenance writers and controls, stable manifest archive, external
retained checkpoints and an exclusive protected TUF cache. All of these and the
current release policy bytes, timestamp pin and builder policy are trusted owner
inputs. The owner determines policy applicability and the signing decision.
The producer supplies no authority. See the [executable example](../tests_published/projected.py).

1. Reserve via the existing whole-tree or two-file projected verifier. Keep
   the source verification and independent build evidence. Explicitly call
   [initialize_publications](../tools/published_catalog.py) once on the selected
   ledger. It adds immutable receipt rows, constraints and a schema marker in
   one transaction. Retain the initial pair outside SQLite. No automatic
   upgrade, recreation, unsigned reset or legacy catalog import.
2. Read `outbox(ledger, manifests, prior=retained_pair)`. Validate those exact
   bytes with Core `validate_pair`. Generate `approval_bytes` with a fresh UUID,
   exact key and SHA-256 of the current owner policy. The signed decision covers
   the full admission, ledger scope, checkpoint and publication prefix. Require
   a fresh approval after intervening writes.
3. The Registry owner approves those exact canonical bytes in a later TUF
   snapshot under the direct target `publication-approvals/<request_id>.json`.
   Keep the delegated proposal, direct review and, for projected builds, both
   projection and build-review targets. The [approval check](../tools/publication_authority.py)
   reuses the established review verifier, builder key separation, DSSE check
   and wheel inspection. It requires the retained root and newer timestamp and
   snapshot versions. Rotation needs separate requalification. TUF can advance
   its cache on a refused write. Never reset or fall back on failure.
4. `publish` recomputes the exact decision inside the ledger writer transaction.
   It verifies the approved evidence, records signed timestamp and targets
   bytes with the receipt, then validates the resulting outbox before commit.
   Retry the same approval, release policy and timestamp pin after a lost
   acknowledgement. This returns the historical receipt without repeating
   verification or changing current state. A different decision cannot reuse
   the UUID or republish the release key.
5. The outbox is derived from immutable publication rows and original ledger
   events in one SQLite snapshot. No queue, mutable publication flag or second
   lifecycle. Every withdrawal and revocation immediately affects that view.
   Regenerate after interruption. For every successful change, retain the
   latest pair independently and supply it on subsequent reads and writes.
   A ledger checkpoint alone cannot detect rollback of a publication made at
   the same reservation sequence.
6. Have the Registry signer cover both `catalog/preview-v0.1.json` and
   `catalog/published-v0.2.json` in a single direct targets view. Use
   [read_authenticated_pair](../tools/published_reader.py) with a separate
   protected consumer cache. Use `reconcile` to compare signed bytes with the
   current owner outbox after refresh. A concurrent change requires a new
   snapshot. A refused refresh never authorizes reuse of an old view.

## What the proof means

The signed pair supports exact, as-of publication selection. Preview alone,
producer signatures and historical receipts are insufficient. Withdrawal and
revocation keep the prior receipt and deny selection. Both targets must fit
the existing bounded profile of 16 keys and 64 KiB per target. Invalid,
unsupported or incomplete histories fail the whole projection.

The direct Registry role is independent of publisher and builder key material.
An additional human reviewer, independent organizational custody, full build
reproduction and production signing are outside this acceptance. Source and
build membership are trusted from the verified reservation. The private
database, archive, clock, metadata cache and external retained pair remain
owner responsibilities. This code does not upload targets or atomically
operate a remote distributor. Reconciliation only covers the checked instant.

## Verification and handoff

The [CI workflow](../.github/workflows/published-admission.yml) runs the
[transaction and trust tests](../tests_published/test_publication.py) in
standard and optimized Python 3.10 and 3.12. It uses disposable TUF keys, two
independent builds of the fixed Core example, concurrent writers, real process
exit on either side of commit, restoration and terminal states. The [isolated
Manager process](../tests_published/paired_consumer.py) receives the exact same
signed metadata and its unchanged v0.1 bundle. It reopens, verifies and rechecks
the wheel. Its own view must remain preview-only and installation must stay on
HOLD. No test key, built wheel or operator state is committed.

Future Manager adoption must own durable retention and recovery of the pair,
then separately verify dependency closure, target compatibility and a reviewed
wheel installation profile. Keep explicit authorization, installation,
execution and activation separate. No service admission or hardware action.
