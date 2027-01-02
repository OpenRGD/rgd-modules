# MOD-DIST-01D.4L · Application producer verification

The selected Profile #9 lock is unchanged. Core #108 at `cb673d2136cdad761ca780c87b875c531ca93aa4` reuses the #106 application statement and defines its companion for the pinned rgd wheel. Run the application workflow from this branch. The conformance action expects the Core application preparation and Profile closure inventory to have finished first. Only the preparation steps need network access.

## Registry input and output

`tools.application_provenance_review.review` replays the original Registry intake, all seven source comparisons and the exact #106 publisher proof for annotated-doc. It independently reconstructs the two materials from the selected repositories, tool wheels, references and submitted archives. Provide the original proof and historical report as separate byte strings. A digest of a discovery response alone cannot establish publisher identity.

- Both proof arguments set to None select the unsigned review `sha256:1b133acf6a5041dd5e5af03c7f0ef77dcf265dcf8d1fc8841743ff09559d5aa0`.
- For signed checks the reviewer supplies two policy digests out of band and separate policy and DSSE bytes for each role. Pass a refreshed, protected single-writer TUF cache and its selected namespace. The existing separation check excludes all four top-level keys and the selected delegated publisher from each builder role. This checks key material only. Namespace ownership, builder operation and organizational independence require separate decisions.
- The conformance job exercises a disposable namespace and two temporary keys over the exact materials. The Manager test can read the public test inputs from the same temporary workspace. No private key leaves memory. Only the unsigned report, companion materials and original pending resolution are exported as review evidence.

The candidate `openrgd.registry-application-provenance.v0.1-candidate` binds the earlier Registry review, lock, owner proposal, Core inventory and paired result. It always retains HOLD. The seven alternatives have zero approvals. The Typer file stays opaque and held. No admission, application release policy, ledger reservation, publication, trusted installation receipt or launch follows. Existing CLI operations remain unchanged.
