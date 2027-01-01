# MOD-DIST-01D.4E · Authenticated on-demand CLI publication

**Offline approval path exercised. Cognition Foundation release on HOLD.**

The [producer decision request](https://github.com/OpenRGD/rgd-cognition/issues/2#issuecomment-8289501341)
tracks the first real release. A passing build verifies bytes. The producer
must separately designate the release and the independent Registry owner
must approve the exact operation. GitHub comments carry no signing authority.

## Inputs and scope

Reuses the [D.4D reservation](MOD-DIST-01D.4D.md) at Registry
`d513bd46707e04b06073e1e173fa514aa71c9d09`. Use the complete
[workflow import paths and pinned dependencies](../.github/workflows/published-admission.yml).
The [Core CLI declaration](https://github.com/OpenRGD/openrgd/blob/a1066436aec8e2efc3dc328261d2fb3052c77329/contracts/build-provenance/v0.3.0/ON_DEMAND_CLI.md)
and [published pair](https://github.com/OpenRGD/openrgd/blob/a6829a7341213568519210a4ebfd3ae0a0f14f02/contracts/release-admission/v0.2.0/published_release.py)
retain their candidate formats. This change adds a Registry convention for
publisher consent within the existing direct delegation.

| Evidence | Revision or SHA-256 |
| --- | --- |
| [COG #43](https://github.com/OpenRGD/rgd-cognition/pull/43) | `c0a1f4aea9db3a890079e2c3b3014c50870d33ad` |
| Git tree | `f2447527452fb8e441817d56e071e44e9e2cfea0` |
| [Foundation ZIP](https://github.com/OpenRGD/rgd-cognition/actions/runs/52863668656/artifacts/18288185978) | `9eff63fbbd68f2cd8355e14b155b0526d27c2f8c922885cf43b06f6d72649a4a` |
| Wheel `rgd_cognition-0.1.0a1-py3-none-any.whl`, 268,884 bytes | `ee24d0b0d32dda5c3fa1a95da007abaaa03e8b12560a7a757941627706b3e742` |
| [Seven-wheel lock](../tests_published/cognition-43-foundation.lock) | `3980049dc0024fcb32edfc1fa4674e04b1181002e4dc744d3c2cb95da326a67f` |
| Original D.4C materials | `6eab606f50ef29e8e3a6a4e71a2a2d3546c28fc723565bd56eced2d3d0830dbe` |
| D.4A target evidence | `31ee507de70c5347ffe1874e64e626c785ffff4759bb0152c3755969b93a1747` |
| Manager #17 | `06cf7e7976e820d025a095ea3e5fbc5beb52e1a1` |

The downloaded artifact matched the independent rebuild from the 57 selected
Git inputs. D.4B verified all six dependency publishers. These checks cover
Foundation on CPython 3.10.22, Linux x86-64, glibc floor 2.17. They do not
attest dependency builds or designate a release. CI reconstructs the report
from pinned sources and archives. Its runner inventory may change the materials
digest. Only the exact producer materials may be submitted for producer approval.

## Owner procedure

1. **COG** chooses the exact source, wheel, lock, OpenRGD ID, SemVer, roles,
   EXT and external mapping for `rgd-cognition = rgd_cognition.__main__:main`
   on demand. No automatic translation from the Python version. A different
   selection needs a new review. The builder owner provides the authorized
   D.4C DSSE and an independent policy pin. Keep signing keys outside the
   Registry process and all secrets outside GitHub.
2. **Registry** performs [D.4D](MOD-DIST-01D.4D.md) with the authorized inputs.
   Keep the private ledger, complete manifests, original evidence and pins,
   retained pair and latest checkpoint, with a single writer for the review
   cache. Use the [D.1 schema](MOD-DIST-01D.1.md) once per ledger. Read its
   current outbox before preparing the proposed decision.

```python
from tools.cli_publication import CliEvidence, prepare_cli_approval
from tools.published_catalog import outbox, publish

prior = outbox(ledger, manifests, prior=retained_pair)
evidence = CliEvidence(selection, inputs, manifest_raw, descriptor_bytes,
                       binding_raw, owner_policy_raw, proofs)
review = dict(ledger=ledger, manifests=manifests, prior=prior, inputs=evidence,
              policy_raw=builder_policy_raw, attestation_raw=dsse)
policy, decision = prepare_cli_approval(request_id=fresh_uuid, **review)
```

   [Preparation](../tools/cli_publication.py) is read-only. Registry replays
   Git membership, reference wheel comparison, DSSE, mapping, dependency
   closure and publisher proofs. It regenerates the one-target D.4A policy.
   The canonical `openrgd.publication-approval.v0.2-candidate` commits
   `PUBLISH_OFFLINE` to that policy digest, exact admission, release key,
   ledger checkpoint, previous publication and fresh request UUID.

3. **Publisher and Registry** independently inspect the policy, evidence and
   decision. In a newer signed TUF view retain all four D.4D targets and add
   both commitments below. Each must cover the identical canonical decision
   bytes. Neither role can replace the other.

| Direct TUF role | Required additional target |
| --- | --- |
| `publisher-<namespace>` | `proposals/<module>/publish-<version>.json` |
| Registry `targets` | `publication-approvals/<request_id>.json` |

4. **Registry** obtains a fresh timestamp digest independently. Keep the
   reservation timestamp in `selection`. Submit the later metadata to the
   existing [transactional writer](../tools/published_catalog.py).

```python
receipt = publish(**review, approval_raw=decision, release_policy_raw=policy,
                  timestamp_sha256=later_pin, metadata_files=later_metadata,
                  cache_dir=protected_review_cache)
current = outbox(ledger, manifests, prior=prior)
```

   The writer selects the profile from the audited reservation, recomputes
   the decision and checks the raw evidence under lock. It requires the same
   root, newer timestamp and snapshot, current builder separation and all six
   commitments. A rejected request creates no publication. A partial refresh
   may advance the cached timestamp alone. Preserve the cache and supply a
   complete current view. An older view cannot lower the observed floor.

5. **Recovery and readback.** Retain the decision, policy, signed approval
   metadata including the delegated role, evidence and new pair independently.
   The existing D.1 receipt commits to the timestamp and direct targets.
   Preserve the full signed chain for a later independent audit. An exact
   retry after losing an acknowledgement returns the historical receipt.
   A changed checkpoint or publication prefix before commit needs a new
   decision. Sign both outbox targets in one view and call `reconcile`
   with a separate reader cache. Refresh that pair on every control change.

## Acceptance and boundaries

The [integration suite](../tests_published/cli_approval.py) uses the real
wheel with disposable DSSE and TUF keys, `org.example.cli` and a temporary
ledger. It tests missing, conflicting or mis-scoped commitments, target
substitution with two signatures, builder key reuse after delegation change,
stale views, interrupted refresh, concurrent retries and terminal controls.
[Unmodified Manager #17](../tests_published/cli_consumer.py) reads only the
authenticated catalog pair. Every restart runs without the input bundle.

| State | Receipt history | Selectable as published | Installation |
| --- | --- | --- | --- |
| Reserved | Empty | No | HOLD |
| Approved and signed pair refreshed | One | Yes | HOLD |
| Withdrawn or revoked | Same receipt | No | HOLD |

Publication leaves the preview reservation unchanged. The Manager remains
the only installation and lifecycle owner. Its existing artifact verifier
does not yet accept the external D.4C/D.4D CLI proof profile. Acquisition
and isolated runtime qualification remain separate. No real release,
installation, execution, activation, Knowledge extra or hardware operation
is part of this test.
