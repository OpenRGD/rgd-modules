# MOD-DIST-01C · Independent module authoring and distribution acceptance

29 December 2026 · Offline candidate · No publication or installation

## Independent input

A separate two-file Git project, `io.example.sample-gaps` version `0.1.0`,
summarizes intervals of at least two nominal periods in an ordered trace.
The module reports observed time gaps. It makes no claim about packet loss
or hardware state. The example uses a reserved namespace and an inert URL.
The module repository, source bundle, wheel and its private review stay
outside the infrastructure repositories.

The author used Core `author.py new`, replaced the function and declaration,
ran `check`, committed both files and used `stage` and `review`. No hand-written
extension descriptor or registration callback was needed. Two separate clones
and clean build environments on one Linux host produced the same 5,271 bytes.
The Registry CLI returned `SOURCE_MATCH_ONLY`. The [existing owner path](MOD-DIST-01B.1.md)
verified the signed build, publisher and Registry targets before recording a
single candidate reservation in temporary storage. The controls and keys
belonged to the test. A fresh reader process consumed each disposition
after the writer and its database had been removed.

| Input | Exact revision or SHA-256 |
| --- | --- |
| External Git commit | `d8382a50f95a25a5281f223ef78f440eb2214dbe` |
| [Core author and verifier](https://github.com/OpenRGD/openrgd/pull/90) | `1d1dd2f4a8a3e9f28ada90943232cae03de122db` |
| [Registry producer](https://github.com/OpenRGD/rgd-modules/commit/ead9165ad7ddbf92c1bb849b8fafdad340f5a9a5) | `ead9165ad7ddbf92c1bb849b8fafdad340f5a9a5` |
| [Manager main](https://github.com/OpenRGD/rgd-module-manager/tree/81839a48a9943288db1c515ff9301867b09fda79) | `81839a48a9943288db1c515ff9301867b09fda79` |
| Manager's original Core | `b06d556291883006d530590a12663059c510184e` |
| Manager's legacy catalog | `0268b3748042d04fd3561553616388368881e04a` |
| Projection | `397b4f420473c60efbecb94c67f24abb31ced75724d487f473393bfda1357b44` |
| Wheel | `c8308065634bd5bb6470deb9d029c5d29ebaf66bdc241b234a762961e1a832af` |
| Expected advisory lock for this capture | `9aca1cc93f0994d9208373b9a0b2cd8e418a322b743430570773ddfd3f00eddb` |

## Independent consumer replay

The [capture](../tests_projected/independent-preview.json) contains three
public test snapshots, their commitments and the planning inputs. Never
bootstrap production trust from this file. The [CI replay](../tests_projected/independent_preview.py)
checks those exact bytes with new ephemeral TUF signatures. It does not rebuild
the external module, repeat the original review or authenticate the original
key custody. Fresh reviews have different receipt, catalog and lock digests.

Using the [workflow](../.github/workflows/projected-admission.yml) checkouts
and dependencies, run `python -IB tests_projected/independent_preview.py .upstream`
and repeat with `-IBO` as an unprivileged user on Linux with AF_UNIX support.

1. With the default service configuration the preview source is unavailable.
   Supply the existing authenticated planning session, host and owner policy
   explicitly. Use the original Manager service, Unix socket and CLI.
2. Discover the exact release only through `CATALOG_PREVIEW`. Compare the
   service lock with the original independently computed lock. The legacy
   catalog stays unchanged and the Manager journal remains empty.
3. Check withdrawal and revocation. Reject planning on either disposition
   and reject stale digests. A newer signature cannot roll the checkpoint back.

**Open boundary.** The stock service launcher supplies no preview session.
A trusted operator still has to assemble and retain the authenticated view,
host and policy through the existing API. Production keys, independent
builder custody, distribution of trust state, publication, installation and
activation remain separate decisions. No special module handling belongs in
Registry, Core, Manager or Console.
