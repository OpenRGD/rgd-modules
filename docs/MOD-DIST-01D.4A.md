# MOD-DIST-01D.4A · Reviewed dependency targets in a publication decision

Draft extension of [Registry D.1](MOD-DIST-01D.1.md) using
[Core #95](https://github.com/OpenRGD/openrgd/tree/bc9126e4a1f6b3db5a44429b807c7d71c9e067c9/contracts/publication-trust/v0.2.0)
and the [existing signed decision](https://github.com/OpenRGD/openrgd/tree/a6829a7341213568519210a4ebfd3ae0a0f14f02/contracts/release-admission/v0.2.0).
Keep the paired catalog, receipt schema, release key and sole ledger writer.

1. Select the reserved root and its authenticated source/build inputs as in D.1.
   The owner supplies a private policy and one to eight distinct exact targets.
   For each, construct `TargetReview` with independently selected Python patch,
   producer lock, exact dependency bytes, submitted evidence and the digest
   of the source license when the Core exception applies. Reject sources or
   locks whose ownership has not been established for the intended review.
2. Call `tools.target_review.review_policy(pair, release_key, root, owner_policy_raw, targets)`
   on the current validated pair. This matches the root to the admission
   and replays all target evidence. Keep these exact policy bytes.
3. Use `approval_bytes(pair, *release_key, request_id, digest(policy))` for the
   existing independent TUF decision. Inspect every selection before signing.
   Supply the policy as `release_policy_raw` to `publish_reviewed` with the
   owner policy, target inputs and ordinary D.1 publication arguments.
   It replays the evidence and delegates current-state, signature, idempotency
   and commit checks to `published_catalog.publish`.
4. Supply the consumer with the exact private policy, selected evidence,
   lock and original dependency filenames. Distribute the owner policy pin
   independently. Current publication and disposition must still be verified.
   Changing the selection set requires a new reviewed release key.

The [tests](../tests_published/test_target_review.py) use disposable signing
keys, a real packaging wheel and a local SQLite ledger. They demonstrate
two patch selections on one release, stale and altered input refusals,
retry and authenticated readback. A legacy opaque policy carries no such
claim. Third-party publisher provenance, service admission and installation
remain on hold. No public catalog entry or operational release is created.
