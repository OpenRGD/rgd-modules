# MOD-DIST-01D.4B · Dependency provenance and producer release admission

This draft connects the existing [D.4A publication decision](MOD-DIST-01D.4A.md)
to [Core publisher verification](https://github.com/OpenRGD/openrgd/tree/549d802b2bbdccb3083eaa8b279f75ae3efdb014/contracts/publication-trust/v0.3.0).
It retains the existing reservation, TUF approval, single ledger and paired read.
No live entry, key, permission, installation or activation was issued.

## Release procedure

1. Select the producer's exact source, root wheel and original dependency lock.
   Use [assess_distribution](../tools/producer_release.py) on one independently
   chosen target at a time. Use `assess_service` for a pinned
   [R04 service](https://github.com/OpenRGD/openrgd/tree/32fd3c2ac5d7766c9871ba10ed938806a41717f1/contracts/source-projection/v0.3.0).
   It reads the lock and license from the selected Git blobs and verifies the
   wheel against the same projection. It can check an explicit script mapping.
   Partial coverage is diagnostic. Neither function reserves a key.
2. Select the owner policy independently of the publisher. Use Core
   `dependency_origin.owner_policy` with the underlying owner policy digest,
   exact evidence digest, producer lock digest and approved publisher pins
   for every selection. Retain the canonical bytes and digest. The reviewed
   wheels and complete public attestation records stay in private custody.
3. For an eligible reserved root call `prepare_policy` with the current
   validated pair, release key, root, owner policy bytes and independently
   supplied digest plus the reviewed `ProducerTarget` records. Reject any
   mismatch or missing publisher. Submit the digest of the returned release
   policy through the existing independent publication approval.
4. Call `publish_producer` with the same trusted owner inputs and ordinary
   publication parameters. It repeats origin checks, then delegates target
   validation and authorization to `publish_reviewed`. Retain the signed
   release policy, owner policy, producer lock and exact public proofs with
   each target for independent Manager review. A prior receipt cannot be
   upgraded by attaching proofs after publication.

A successful PyPI publication signature binds a distribution to a specific
workflow. The producer's build custody and the source of every dependency
are separate claims. Current withdrawal, revocation and rollback protections
continue to apply.

## Actual producer reviews on 30 December 2026

| Candidate | Evidence | Disposition |
| --- | --- | --- |
| [PERIPH main](https://github.com/OpenRGD/rgd-periph/tree/7741790b65da1ebbd3ee1127162ab98bc89e4300) | 16 selected Git inputs, 24,684-byte service wheel, 8 exact dependency hashes, 5 PyPI publisher proofs including rpds-py. | **HOLD** before reservation. Missing proofs for jsonschema 4.23.0, rfc3339-validator 0.1.4 and six 1.17.0. Explicit EXT script mapping, supported service build provenance and release reservation are also absent. |
| [Cognition #43](https://github.com/OpenRGD/rgd-cognition/tree/59a121392aef9a141bdbce15a785bf4e4933b714) | Foundation CPython 3.10.22. The producer's own lock tool selects the root and 6 dependencies. All 6 publisher proofs verify. Both original platform tag orderings are pinned for rpds-py 0.27.1. | **PASS** for this sample closure and publisher set. **HOLD** producer admission pending the actual owner decision, supported package projection, authenticated build and reservation. Knowledge, model assets and provider execution are outside this review. |

The [observed Foundation lock](../tests_published/cognition-43-foundation.lock)
has digest `sha256:3980049dc0024fcb32edfc1fa4674e04b1181002e4dc744d3c2cb95da326a67f`.
The locally rebuilt wheel has digest
`sha256:ee24d0b0d32dda5c3fa1a95da007abaaa03e8b12560a7a757941627706b3e742`.
Both producers trigger a setuptools namespace warning for their schema
directories. Seven JSON resources per wheel match their respective sources.
The review host rebuilds the Cognition wheel and compares lock bytes for the
3.10 target. No target interpreter execution is inferred from this replay.

The [tests](../tests_published/producers.py) also use the existing disposable
admitted root with a real attrs dependency to exercise the full positive
path, including a signed TUF decision, authenticated readback, retries,
withdrawal, missing evidence and scope changes. The test signs neither
PERIPH nor Cognition. The [preparation step](../tests_published/prepare_producers.sh)
keeps material acquisition separate from offline verification.
