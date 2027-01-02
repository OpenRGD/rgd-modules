# MOD-DIST-01D.4J · Offline CLI profile publication

Candidate on [Registry #18](https://github.com/OpenRGD/rgd-modules/pull/18).
Use the [Core contract](https://github.com/OpenRGD/openrgd/blob/d30a2ad489ca8bdc2cb8ac45d3e0251a2988a9ad/contracts/build-provenance/v0.3.0/RUNTIME_PROFILE.md)
at `d30a2ad489ca8bdc2cb8ac45d3e0251a2988a9ad` together with the existing D.4E pins.

## Owner procedure

1. Reserve the external CLI through D.4D. Review the canonical command document
   separately. Compare the release, wheel, commands, options and ceilings to the intended
   product. Supply the selected digest independently of the submitted bytes.
2. Use the existing D.4E evidence and read-only preparation procedure.

```python
from tools.cli_publication import ProfiledCliEvidence, prepare_cli_approval

review = ProfiledCliEvidence(**vars(cli_evidence), profile_raw=author_bytes,
                             profile_sha256=reviewed_digest)
policy, decision = prepare_cli_approval(ledger, manifests, prior=retained_pair,
                                       request_id=request_id, inputs=review,
                                       policy_raw=builder_policy, attestation_raw=dsse)
```

3. Both publisher and Registry review the entire returned policy. Verify its
   digest against the decision before signing. Both existing TUF roles must
   cover the **same decision bytes** at their respective D.4E paths. The
   digest binds the target policy, admission, mapping and exact profile.
4. Call the existing `tools.published_catalog.publish` with that decision,
   `release_policy_raw=policy`, `inputs=review` and the normal evidence, cache,
   metadata and owner pins. A new commit repeats verification under the writer
   lock. A retry of an already committed decision only retrieves its receipt.
5. Retain the immutable returned policy bytes with the released wheel evidence
   at `runtime/release-policy.json`. The catalog pair carries the commitment.
   The Registry ledger retains the receipt. An outbox alone cannot reconstruct
   missing artifact files. Sign the current pair through the normal procedure.

The existing `CliEvidence` path remains byte-compatible with D.4E. It cannot
strip a profile from an approved decision. Changing an already published
command set requires a new release. Withdrawal and revocation use the single
release ledger. A valid profile has no installation or execution authority.

The [acceptance test](../tests_published/cli_approval.py) uses the COG #43
Foundation wheel, test-only keys and a temporary ledger. Manager #17 checks
pair readability on restart. Execution requires the profile-aware Manager.
No live namespace, keys or production publication are involved.
