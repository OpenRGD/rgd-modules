# MOD-DIST-01B · Registry admission and independent source verification

29 December 2026 · Offline candidate · Maintainer review

**ACCEPT for offline review** of a passive Python command. **CHANGE required**
in Core build provenance before projected sources can enter the authenticated
catalog preview. **HOLD** release reservation through this path, publication,
installation, service admission and activation.

## What changes for an author

Keep the two files from the [Core guide](https://github.com/OpenRGD/openrgd/blob/f3f0fde9ba684f04a0f44bedad927f7274b9db78/contracts/source-projection/v0.2.0/README.md).
Commit `pyproject.toml` and `module.py`, use Core `stage`, build separately and
submit the exact projection and wheel. The publisher can obtain the existing
ReleaseProposal from the `proposal` member of Core's review. The reviewer
regenerates it independently. There is no new author manifest, publisher
credential in the wheel, catalog edit, or tool to run on the robot.

## Decisions and owners

| Step | Evidence | Result |
| --- | --- | --- |
| [Local comparison](../tools/check_projected_source.py) | Registry chooses the release key, repository mapping, Git commit, approved recipe, projection digest and independent rebuild. Core regenerates the projection and verifies the wheel. Registry recomputes the proposal and checks the legacy catalog. | `SOURCE_MATCH_ONLY` plus the unsigned proposal. No publisher trust follows. |
| [Registry intake](../tools/projected_review.py) | Replay from bytes, require exact proposal serialization, existing delegated publisher and Registry review signatures, direct Registry commitment to the projection in the same TUF view, and an exact audited ledger checkpoint with the key still free. | `ADMITTED_FOR_REVIEW_ONLY` on that view. No new ledger event or catalog entry. |
| [Existing build provenance](BUILD_PROVENANCE_EXT_01B3D.md) | The v0.1 builder profile requires committed package files and descriptors under one import root. A two-file project generates six of the build inputs. | `SOURCE_LAYOUT_UNSUPPORTED` even with a valid test signature over the incompatible claim. A TUF-only reservation fails catalog projection with `PROVENANCE_CONTEXT_REQUIRED`. |
| [Authenticated preview](RELEASE_ADMISSION_EXT_01B4.md) | Positive control using the original whole-tree fixture, DSSE, delegated TUF review, candidate receipt and separately signed catalog. | Manager can plan the control. The new key is absent. Host compatibility, dependency closure and installation remain unverified. |

Use the same [publication bridge](../tools/review_publication.py),
[trust client](../tools/review_trusted_candidate.py) and
[ledger](../tools/release_ledger.py). Intake reads the latest disposition and
checkpoint in one audited transaction. The tool has no reservation callback.
A point-in-time result cannot prevent a later conflict or a new withdrawal.
Any future writer must repeat authorization and uniqueness checks inside its
transaction. The Manager retains sole custody of installation, jobs and
receipts. PERIPH owns resource admission and lifecycle.

## Independent comparison

Use a trusted, clean Registry checkout and the exact Core checkout below.
Use an isolated Python 3.10 or 3.12 environment with the pinned dependencies
in the [workflow](../.github/workflows/projected-admission.yml). Run from the
Registry root. Supply reviewed values independently of the submitted files.

```bash
python -IB tools/check_projected_source.py \
  --core "$core" --store "$reviewer_git" \
  --repository "$repository_uri" --commit "$commit" \
  --module "$module_id" --version "$module_version" --recipe passive-command-1 \
  --projection-sha256 "$reviewed_projection" \
  --projection "$submission/source-projection.json" \
  --wheel "$submission/$filename" --rebuilt "$reviewer_dist/$filename"
```

Derive `reviewed_projection` (including `sha256:`) from Core `stage` on a
clean, independently selected checkout at the exact commit. Inspect the
source, generated files, build configuration and toolchain. Obtain the
reference wheel from a separate approved build of those inputs in a suitable
isolated environment. The comparison never runs a build or imports the
module. It rejects identical file paths and hard links. Copying a submitted
file does not establish independence. The caller must control source mapping,
rebuild custody, environment, clock and stable local storage.

Success writes one JSON result to stdout. Exit 2 stops the local comparison.
The wheel comparison covers every byte, including archive and metadata bytes
outside the selected Python files. Matching bytes prove equality with the
reference supplied. They do not prove that the builder is trusted, the build
is hermetic, arbitrary Python is safe, or a particular host is compatible.

## Authenticated review

Call `admit_for_review` in a trusted process with a separately provisioned
`Selection` and the untrusted `Submission`. See the [synthetic example](../tests_projected/replay.py).
The local result is diagnostic. Never accept a report as input authority.

- Select the namespace, private single-writer TUF cache, bootstrap root
  (empty cache only), expected digest of the current timestamp bytes,
  ledger identity and exact retained checkpoint outside the submission.
  Reuse the protected cache for subsequent reads. Do not copy these pins
  from an incoming bundle. The fixture controls both test sides explicitly.
- Require the existing publisher proposal and top-level review paths.
  The same authenticated top-level targets metadata must directly commit
  `projections/<module_id>/<module_version>.json` by length and SHA-256.
  The bytes are the existing Core v0.2.0 projection. This additional target
  convention applies only to this opt-in review. Other paths are unchanged.
- Require the refreshed cached timestamp to match the selected bytes.
  Check the projection against the same targets metadata. Reject missing,
  expired, withdrawn, mismatched or rolled-back evidence. A failed refresh
  may have advanced the TUF cache. Recover explicitly without resetting it.
- Reconcile the exact checkpoint, catalog and ledger identity, prior proposal
  and current disposition. Deny reserved, conflicting, withdrawn and revoked
  keys, including after reopening the ledger. An exact historical retry
  remains a receipt lookup. It cannot grant current admission.
- Preserve the original evidence separately for review. The protected cache
  and SQLite read are distinct operations. The caller must supply a coherent
  pair. There is no atomic trust and ledger snapshot or live freshness proof.

## Reproduction and compatibility

| Source | Selected revision | Scope |
| --- | --- | --- |
| [Registry main](https://github.com/OpenRGD/rgd-modules/commit/ceea2c90ab5d8511e1d54724f7056b7c84a5a52f) | `ceea2c90ab5d8511e1d54724f7056b7c84a5a52f` | Same tools tree as [Registry #11](https://github.com/OpenRGD/rgd-modules/pull/11) at `1cafe62fefb8d8b329479fee0cea5164caefd32c`. Reviews remain independent. |
| [Core #90](https://github.com/OpenRGD/openrgd/pull/90) | `f3f0fde9ba684f04a0f44bedad927f7274b9db78` | Opt-in source-projection v0.2.0 on main `f658019b4c2a31b56303629ac1ae46762e68553c`. Preserve the existing Registry integration pin `b06d556291883006d530590a12663059c510184e`. |
| [Manager main](https://github.com/OpenRGD/rgd-module-manager/commit/81839a48a9943288db1c515ff9301867b09fda79) | `81839a48a9943288db1c515ff9301867b09fda79` | Real discovery, planning and install grammar. No dependency on [#9](https://github.com/OpenRGD/rgd-module-manager/pull/9) or [#10](https://github.com/OpenRGD/rgd-module-manager/pull/10). |
| [Visual](https://github.com/OpenRGD/rgd-visual-feedback/commit/b359add664a00ab738d571015a07066964ea30f0) | `b359add664a00ab738d571015a07066964ea30f0` | Historical R04 only. Independently rebuild the 24 selected files and two generated outputs. Preserve the 41,314-byte reference. |
| [PERIPH](https://github.com/OpenRGD/rgd-periph/commit/7741790b65da1ebbd3ee1127162ab98bc89e4300) | `7741790b65da1ebbd3ee1127162ab98bc89e4300` | Both scripts excluded. The whole-tree limit remains in force. No service or device is started. |

Check out the four upstream repositories at those exact commits under
`.upstream/{core,manager,visual,periph}` as clean Git directories. This
test builds only fixed examples. Test signatures, caches, controls, ledger
events and receipts live in disposable directories.

```bash
set -euo pipefail
export PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
for mode in -IB -IBO; do
  python "$mode" tests_projected/replay.py .upstream
done
git diff --exit-code HEAD -- registry rgd_registry
```

## Next owner decision

**MOD-DIST-01B.1 · Projected build provenance and authenticated preview**.
Core EXT should version the build type and provenance review for selected
Git inputs, generated outputs, recipe, complete build materials and toolchain,
with the exact projection and wheel as explicit commitments. Preserve the
whole-tree profile and refuse implicit conversion. Registry can then verify
the attestation and builder role separation, bind the evidence to a candidate
receipt, and test the signed preview through Manager with current withdrawal,
revocation and recovery. No new installer, catalog, or authority follows.
