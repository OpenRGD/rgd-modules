# MOD-DIST-01D.4K — Application intake

Stacked on Registry #19. The offline `tools.application_intake.review` accepts
bytes and two trusted, locally provisioned Git stores. Use Core #105 at
`eb1a7437914a35112aa2241717e23f497c01bf52` with the additional projection at
`32fd3c2ac5d7766c9871ba10ed938806a41717f1`. No Registry keys are required.

The selected [Profile #8 artifact](https://github.com/OpenRGD/rgd-profile/actions/runs/53272098010/artifacts/18455491935)
has SHA-256 `04f11183b286ffdeebf9a3816fc2252309d200e6f9508874cea9ee040e89d373`.
Its producer inventory is pinned independently. CI reconstructs that inventory
with the same Profile tool, after reconstructing the two roots from selected
sources. Review compares the entire inventory including inactive Requires-Dist
rows to wheel metadata, while Core verifies the active graph, resources, lock,
rebuilds and selected source files. A separate local comparison used the
original artifact's ten wheel bytes, lock and evidence.

| Output | Pin |
| --- | --- |
| Core materials | sha256:88deadd17d1d6ccdc317f9187773d321f0faf8c66e4bf2db48433978112918b1 |
| Registry review | sha256:d7153552fbbd9f95287ac088222924d5ac8306aa63af2a542384b69058b7e28f |

**Technical PASS, release HOLD.** The candidate does not qualify as a CLI
release. The editor needs its own declared license and namespace decision,
and an owner decision on the held Markdown document in Typer. The larger
Pygments archive is reviewed under the separate, bounded pure-wheel policy.
Both roots and third-party packages still require authenticated provenance,
the Core consumer needs a trusted companion receipt and the publisher must
approve the release independently. These decisions cannot be supplied by
a producer inventory. No reservation, trusted target, catalog entry,
activation or scheduling is produced. Any changed input requires fresh review.
