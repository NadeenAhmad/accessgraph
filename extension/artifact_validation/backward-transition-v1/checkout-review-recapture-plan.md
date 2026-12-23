# Combined Checkout Review recapture plan

Status: preparation only. Independent implementation review, committed source and separate acquisition authorization are required. No run in this plan has been formally acquired or approved. Preserve AccessGraph 1.0.1 and the existing seven-case backward-transition-v1 package unchanged; use a separate Checkout cohort.

## Scope and capture order

Capture twelve case runs, consisting of a clean and a single-seed run for each of the six cases. Use the existing Checkout fixture workflow and establish the submitted address and payment details through the UI. Do not initialize a fabricated Review destination or combine seed profiles.

Use the established synthetic fixture values Jordan Lee, expiry 12/30, synthetic Visa 4242424242424242 and synthetic security code 123. No real payment details, transactions or external sites.

| Case | Cart | Focal capture and obligation |
| --- | --- | --- |
| co-sem-074 | Desk lamp, quantity 1 | Review CO-S005: Desk lamp line-total cell changes only its column-header association from Line total to Quantity. |
| co-sem-075 | Desk lamp, quantity 1 | Review CO-S005: Desk lamp quantity cell changes only its column-header association from Quantity to Line total. |
| co-sem-131 | Desk lamp and Notebook set, quantity 1 each | Review CO-S005: only the Desk lamp line-total row-header reference changes to Notebook set. |
| co-sem-132 | Desk lamp and Notebook set, quantity 1 each | Review CO-S005: only the two line-total row-header references are exchanged. |
| co-sem-141 | Desk lamp and Notebook set, quantity 1 each | Capture Review immediately before clicking Edit Desk lamp quantity, then capture the open editor. Both have canonical ID CO-S005 but distinct run-local IDs and focused names. Only the heading changes to Edit Notebook set quantity; the modal name changes by derivation. Check Save, Cancel and actual Desk lamp update without replacing the focal capture. |
| co-sem-142 | Desk lamp, quantity 1 | Capture the populated Payment CO-S004 immediately before Continue to review, then Review CO-S005. Only Payment method: Visa changes to Payment method: Mastercard; the region name changes by derivation. Preserve the submitted brand and identical masked summary. |

Retain the complete authentic preceding path and transition metadata. The four historical cases have materialized Review at state_0004 in both published variants; preserve the same intended workflows and bind the actual new state identifiers rather than assuming them. For co-sem-141 use focused names review and review-quantity-editor; for co-sem-142 use payment-populated and review.

Preserve two additional clean counterfactual recordings for independent design review, separate from the twelve case runs: co-sem-141 with the same two-item cart and Edit Notebook set quantity, and co-sem-142 with the synthetic Mastercard 5555555555594242 and identical other inputs. These are supplemental checks, not new authoritative graph-reference recipes, approvals or dataset members. The modal/Review destinations must match their respective misleading seeded destinations without substituting evidence across runs.

## Existing evidence and co-sem-075 reconciliation

The published dataset contains eight materialized Review runs (co-sem-074, co-sem-075, co-sem-131 and co-sem-132, each clean and seeded at state_0004). No other accepted case materializes Review, and no existing reference materializes or contains a Review graph node. Another 102 accepted Checkout cases contain graph-only Review nodes; check workflow compatibility but do not automatically recapture them. The Payment input UI and behavior are unchanged.

The common clean changes are the product-specific Edit controls in the Review quantity cells and the brand-specific Review payment heading. Both must be present in all six new pairs. Retain the original table structure, exact numeric values, caption, row and column coordinates, header IDs, header resolution and behavior. Validate full DOM and AX isolation, not just the changed attribute.

The frozen extractor now reports co-sem-075 quantity-cell text as exactly `1 Edit` (numeric value remains `1`). The existing registry still describes the published historical capture. At combined recapture, prepare a reviewed, versioned binding for the new evidence:

- Change `expected_candidate.target_text`, `expected_evidence.data_cell.text` and `expected_evidence.context.target_text` from `1` to `1 Edit`.
- Update the same embedded metadata in the new contract's authoritative effect value and the exact registry/scaffolding assertions. Keep the existing case ID, profile, subject, route, canonical state, row 1/column 1, caption, header/data-cell counts, all-resolved requirement and expected header IDs. No substring matching or matcher relaxation.
- The new contract must still allow only the quantity cell's headers attribute difference (Desk lamp + Quantity versus Desk lamp + Line total); no AX replacements are expected for this association fault. Verify this against the real new pair. Bind the new contract, registry, approval and capture digests to the new versions; do not rewrite historic contracts, approvals or release evidence.
- Verify unchanged exact line-total bindings for co-sem-074, co-sem-131 and co-sem-132 against the recaptured pairs; update only genuinely affected versioned provenance or evidence metadata.

## Pre-acquisition and validation requirements

After review, commit the two application implementations and the reviewed acquisition preparation. Use the existing benchmark-specific runner and validators; extend the Checkout runner for the two new incoming transitions and neutral focused-state names, not the frozen detector. The standard runner currently stops at Review. Prepare the separate six-case contracts, membership, scoped tracker, graph requirements and inventory before formal capture. Require complete contract coverage and reject missing cases.

Pin the actual committed application source/tree, raw source bytes, dependency lock/installed identities, runtime and build inventory. Record provenance per run. Use a fresh separate package and verify all artifact hashes. Keep existing capture packages, dataset membership and authoritative approvals intact. Run the existing strict validator, including complete source/destination comparisons for both new cases; do not claim approval or activation from technical PASS.

For co-sem-142, the source form's live synthetic number must be present in the source DOM and accessibility context and linked by the recorded submit edge. The destination must not expose the full number, security code, brand-specific data attributes or another brand indicator. The existing frozen incoming candidate reports Continue to review and the new heading, but the focused test captures' synthetic number is absent from both graph-context and history-context text prompts. This is a separate evaluation-context limitation for Nadeen to assess. Do not change the detection pipeline or inject an expected brand into candidate evidence. No model calls are authorized.

After validation and independent review, integrate only accepted, versioned evidence into the canonical dataset structure. The development-only plans, contracts and validation machinery remain temporary.
