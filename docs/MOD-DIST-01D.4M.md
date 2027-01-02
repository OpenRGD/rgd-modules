# MOD-DIST-01D.4M · Authenticated offline application publication

## Compatibility and inputs

Use Core #109 at `e655f78a707c26e6ef288b366f224de97cc26dbb`, its original #106 producer selection and the unchanged published pair contract at `a6829a7341213568519210a4ebfd3ae0a0f14f02`. Keep Registry #22 at `6c5d146d8c9fec9ba21e328b648233b27f05f4b9` as the pinned sibling providing `tools.application_owner_approval` on the reviewer path, after this checkout. The conformance action provisions these inputs explicitly. Registry #23 remains the source and build verifier. No changes to the ledger schema, publication transaction, outbox, installer or legacy catalog are required.

The operator controls the selection, exact private ledger, retained checkpoint, trusted root, protected TUF cache, policy digests and independent rebuilds. Original evidence must remain available. Never derive pins or local paths from a submission. Give the cache one writer and access only from the selected owner process.

## Decision sequence

1. Reproduce the passive declaration and review through #22. Use `prepare_binding` with the actual materials, owner decision digest and two policy and DSSE pairs. The binding includes both wheels, both attestations, source resolution, the entire closure and Core inventory. Select its digest independently. Both roles must review the exact additional target. A #22 candidate decision alone cannot reserve this profile.
2. Call `reserve_application` with `ApplicationEvidence`, original application policy and attestation, request, evidence, retained inputs and metadata. Replay source, historical publisher and builder proofs. Require both direct commitments to the binding in the same authenticated view as the earlier decision. `CandidateLedger.apply` serializes and stores the context. A retry of identical inputs returns only the initial receipt.
3. Obtain the current pair through `outbox`. `prepare_application_approval` returns the exact policy and an unsigned approval tied to that admission, checkpoint, previous publication and a fresh request ID. Review the offline-only source and opaque-document dispositions. Both roles must sign the same approval in a later snapshot and timestamp. Include the original proposal, review, #22 decision and binding targets again.
4. Call `published_catalog.publish` with the same evidence, protected cache, policy bytes, approval, fresh metadata and trusted timestamp pin. Recheck the originals under the existing transaction. A refused attempt can advance trusted metadata floors but cannot insert a publication. Keep the resulting policy and artifacts for independent readback.
5. Sign the current preview and published catalog as before. Use `reconcile` against the retained pair. Withdrawal and revocation keep historical receipts and block current selection. The release grants no permission to install or run anything.

| Exact bytes | Registry target | Delegated publisher target |
| --- | --- | --- |
| #22 review decision | `application-approvals/{id}/{version}.json` | `proposals/{id}/application-approval-{version}.json` |
| Build pair and dependency binding | `application-bindings/{id}/{version}.json` | `proposals/{id}/application-binding-{version}.json` |
| Publication approval | `publication-approvals/{request_id}.json` | `proposals/{id}/publish-{version}.json` |

## Acceptance and limits

The workflow signs only org.example.profile with test keys. It exercises missing or inconsistent role commitments, proof drift, idempotency, exact offline publication, authenticated readback, both terminal controls and restart. The control authorizer is the existing ledger test fixture. The public test inputs for Manager stay in the temporary runner workspace. Only the earlier unsigned review artifacts are uploaded.

The org.openrgd.profile proposal, operational namespace, builder identities, seven owner dispositions, held document, trusted installation receipt and interactive runtime remain on hold. Historical publisher coverage is unchanged.

### Replaying changing public index observations

The original source decision commits to complete PyPI JSON responses. In the 4M run only Typer's top-level last_serial changed from 46008225 (Core #108 artifact 18468075809) to 46140532 (#109 artifact 18473057798). The conformance input adapter verifies the live wheel and non-yanked status first. For each of the seven releases it then restores the selected historical serial in memory and requires the exact original full-response SHA-256. A lower counter, ambiguous field or any other changed byte fails. Current responses stay untouched and both digests are logged on a counter change. No production verifier, prior selection or owner decision pin is changed.
