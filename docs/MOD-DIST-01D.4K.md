# MOD-DIST-01D.4K — Application intake

Stacked on Registry #19. The offline `tools.application_intake.review` accepts
bytes and two trusted, locally provisioned Git stores. Use Core #105 at
`6dc425fe9fb4e8400aca14569265a3ad1cd039e0` with the additional projection at
`32fd3c2ac5d7766c9871ba10ed938806a41717f1`. No Registry keys are required.

The selected [Profile #9 artifact](https://github.com/OpenRGD/rgd-profile/actions/runs/53277770256/artifacts/18457297183)
has SHA-256 `18d03c0198f68ab52fd56f99108ea0a05f8b6c779bdcfe092fe2a9b5b69d3952`.
Its producer inventory is pinned independently. CI reconstructs that inventory
with the same Profile tool, after reconstructing the application and its declared Core wheel from selected
sources. Review compares the entire inventory including inactive Requires-Dist
rows to wheel metadata, while Core verifies the active graph, resources, lock,
rebuilds and selected source files. A separate local comparison used the
original artifact's ten wheel bytes, lock and evidence.

| Output | Pin |
| --- | --- |
| Core materials | sha256:1a8c279230a09ae1bcddc038bc7adec41a17ee6ab3a4b3e2671cf6d5157be2e7 |
| Registry review | sha256:c361ad754e8d71406612d13d34bd8f419aeef525119129d4e3e4006208730bcf |

Core #106 (`900a93cf75ae6c9564094a0c9973c09d5370370c`) supplies the
producer materials and single-root graph. The selected MIT license, wheel
members, exact rgd==0.1.1 edge and tool hashes match the independent check.
The archived #7/#8 lock remains inadmissible for this candidate even though
the version number has not changed.

**Technical PASS, release HOLD.** The pinned [historical origin review](https://github.com/OpenRGD/openrgd/actions/runs/53278524496/artifacts/18457802269)
covers only annotated-doc 0.0.4. This Registry review references that evidence
by digest and exact wheel. It never authenticates an issuer from a producer
inventory. Seven external publisher reviews are missing. Pygments requires
the separate bounded pure-wheel policy. Resolve the held Markdown member in
Typer, namespace, producer designation, authenticated build provenance,
Core receipt and release approval independently. No reservation, trusted
target, catalog entry, activation or scheduling is produced. Any changed
input requires fresh review.
