# Checkout Review extension of backward-transition-v1

Preparation only. The six contracts and capture plan await independent review. The previous seven-case plan, contracts, reference recipes, evidence, inventories and approval status are unchanged. This batch uses a new manifest with thirteen case entries and the original extension tracker plus the scoped six-row Checkout tracker. It does not change the accepted 300-case release or authorize activation.

## Acquisition scope

| Case | Cart | Focal state | Expected difference |
| --- | --- | --- | --- |
| co-sem-074 | Desk lamp | state_0004 Review | Desk lamp line total column header |
| co-sem-075 | Desk lamp | state_0004 Review | Desk lamp quantity column header |
| co-sem-131 | Both products | state_0004 Review | Desk lamp line total row header |
| co-sem-132 | Both products | state_0004 Review | Both line total row headers |
| co-sem-141 | Both products, quantity 1 | state_0005 quantity editor | Desk lamp heading becomes Notebook set |
| co-sem-142 | Desk lamp | state_0004 Review | Visa heading becomes Mastercard |

All six pairs retain the ordinary Products, Cart, Address, Payment, Review path. The source of co-sem-141 is state_0004 (CO-S005); the actual product-specific Edit click leads to state_0005 (also CO-S005). Verify Cancel and Save after the focal capture. For co-sem-142, state_0003 is the populated Payment source (CO-S004), rather than the earlier empty form. The action path and preceding edge explicitly include the form filling; the outgoing trigger is the actual Continue to review button. The full synthetic number must survive in source DOM and extracted form values, but not in Review evidence. Neither case alters payment or quantity behavior.

The capture plan requires twelve Checkout case runs (four new and eight replacements) and two separate clean counterfactuals under `counterfactuals/`: Edit Notebook set with equal quantities and a synthetic Mastercard with the same masked details. Neither counterfactual is a graph reference or accepted benchmark member. Both must match the corresponding seeded destination in DOM and AX. Preserve their authentic preceding actions and separate provenance.

The four historical contracts retain their exact prior allowances and authoritative effects, except for the three required co-sem-075 text bindings from `1` to `1 Edit`. The numeric quantity remains `1`. Header IDs, resolution, counts, coordinates, target and isolation assertions are unchanged. Historical contract paths and hashes are recorded in the new versions. Published artifacts and approvals are not rewritten; the live registry now targets the upcoming replacement evidence for co-sem-075. Do not mix it with the older materialized quantity-cell binding when evaluating the historical release.

Only eight published runs materialize Review, all from the four replacement cases. Another 102 Checkout cases have graph-only Review nodes, which require workflow compatibility checks rather than automatic materialized-state recapture. No historical reference has a Review node. The two retained Course Portal references remain pending maintainer approval.

## Before formal acquisition

Independently review and commit this preparation under separate authorization. Supply that exact commit and tree. The new capture plan pins the actual tracked Checkout bytes, contracts, scoped validation inputs and original evidence inventory. The runner requires clean committed source, installed dependencies and a fresh external output. It verifies retained bytes before copying the existing sixteen runs, builds Checkout only, verifies source/dependency/build inventories around each new run and binds each run to the actual commit and plan. It uses the benchmark-specific caret-preserving page adapter for all Checkout runs. Do not rebind the copied runs to the new commit. Thirty run directories will result: sixteen retained, twelve new/replacement case runs and two clean controls. No previous reports are copied as new validation results.

After explicit authorization, from the repository root:

```powershell
python -B -m extension.scripts.backward_transition_capture --capture --checkout-review `
  --commit <reviewed-commit> --tree <reviewed-tree> `
  --output D:\Thesis\checkpoint-reviews\accessgraph-backward-transition-v1-checkout-review-v1
```

Run the existing validator against the combined output:

```powershell
$c = 'extension/artifact_validation/backward-transition-v1'
$b = "$c/checkout-review-v1"
$out = 'D:\Thesis\checkpoint-reviews\accessgraph-backward-transition-v1-checkout-review-v1'
python -B -m extension.tools.validate_artifact_contracts `
  --manifest "$b/validation-manifest.json" --expected-cohort "$b/cohort-membership.json" `
  --artifact-root $out --graph-reference-root "$out/references" `
  --graph-recipes "$c/cp-sem-066-reference-recipes.json" `
  --graph-requirements "$b/graph-validation-requirements.json" `
  --tracker "$c/cohort-tracker.csv" --checkout-tracker "$b/checkout-tracker.csv" `
  --graph-inventory "$b/graph-inventory.json"
```

Before acquisition the validator should report 13 INSUFFICIENT_EVIDENCE and zero FAIL on an absent root; against the retained evidence root it should report seven PASS and six INSUFFICIENT_EVIDENCE, both retained references PASS. After acquisition require thirteen PASS, both references PASS, exact recorded transitions, fully accounted mutations, both counterfactual comparisons, actual per-run source identities and complete artifact inventories. Preserve diagnostics on failure; do not weaken the contract. Technical validation does not imply maintainer acceptance. The old D1 handoff is unchanged; do not claim new Checkout evidence is available to D1 until acquired and linked.

## Frozen-tool limitation

The co-sem-142 populated source carries the decisive synthetic card number and a human can identify the brand. The previously reviewed frozen graph/history text confirmation prompts retain the generic Continue to review trigger but omit that number. This limits the automated context, not the benchmark case. Do not modify the case or the frozen tool to compensate. The original freeze-record working-tree line-ending limitation and historical Task Manager README digest discrepancy remain unchanged.
