# Checkout Review: independent review and temporary handoff

Technical pass, not dataset activation or reference approval. No evaluation calls. Acquisition commit 6573f74069d85fd3a996948d01a92848bbe55e6a, tree 28e96d7e97129645f36056d4136f971087c5c491. This is the six-case Checkout increment, not a second copy of the seven-case cohort.

## Publication inventory

The CSV is an allowlist, not a request to add an entire directory. The source root is the original external package next to the independent-review directory. Copy only its 430 listed files (27,568,137 bytes) to the indicated repository-relative destinations, preserving every byte. The evidence root is checkout-review-v1/evidence. No files have been staged or published.

- 358 files in twelve paired runs: four new runs for 141/142 and eight replacement runs for 074/075/131/132. These replacements do not create eight additional cases.
- 63 files in two independent clean controls. Keep them under counterfactuals/, never as negative twins, reference recipes or accepted cases.
- Six Checkout reports and three batch records (composition, validation summary, acquisition verification). Keep the original absolute paths as historical provenance, not runtime locations. The composition file is a capture-time record. The later validation summary and independent recheck determine technical status. Do not rewrite pinned draft contracts or status fields.
- Exclude all 241 previously published run files and seven old case report files. The original package.sha256 is for the full external package; do not install it as a checksum list for the smaller increment. Use checkout-evidence.sha256 rooted at the proposed evidence folder. Retain the prior combined-evidence.sha256 in the parent and reuse the published reference recipes and seven contracts. No approved release files change.
- Place the temporary handoff files alongside the existing checkout-review-v1 configurations, not inside evidence. Preserve the existing attributes and apply the supplied scoped byte rules before a future authorized add. Verify checkout-evidence.sha256 against both staged blobs and a fresh checkout. Exclude both independent-review scratch trees and all generated candidates, scores, copied code, run roots and provider caches. No raw new Checkout evidence has been copied into this handoff.
- Human review only: the populated Payment screenshot and form artifacts intentionally expose synthetic fixture details. Check distribution permissions and local-path disclosure before external redistribution. Existing Course Portal reference checks are technical passes, not maintainer approval. Keep the two references and previous evidence at the prior paths. No new graph references.
- For a combined 13-case manifest replay, use a fresh external artifact root. Overlay the parent evidence/cases and evidence/references there, then add only the six Checkout case folders and the two controls to that external copy. Run the existing README validator command with that external root. Do not overwrite or mix old reports with fresh reports. The validator does not score the two controls; check their identities and destination comparisons separately.

## Read-only review results

All 678 full-package inventory entries verified against the supplied digest, with 30 exact run inventories and original source bindings. The sixteen historical runs are identical to the already tracked evidence. The 14 Checkout records share actual local source, lockfile, dependency, build output, runtime and browser identities. This verifies recorded build bytes, not a second reproducible build. 51 of 53 tracked application files are CRLF renderings of LF Git blobs; two are raw matches. The pinned checkout is byte-specific. The two registry family inputs in the acquisition plan are pinned to CRLF bytes. A new LF export is suitable for offline linking but not automatically for raw-byte acquisition preflight. Do not rewrite capture-plan digests or normalize evidence.

Thirteen cases passed independently, including both retained Course Portal destination checks. The four table faults are still exact: desk-lamp total points to Quantity (074), quantity points to Line total (075), wrong product row for the desk-lamp total (131), reciprocal row associations (132). The exact text in all three 075 bindings is 1 Edit. The seeded cell matches the scorer, while the clean mapping and stale text fail.

141: state_0004 to state_0005, both CO-S005. Edit Desk lamp quantity was the actual click with both quantities one. Only the heading text changes to Edit Notebook set quantity and the derived AX heading/dialog names follow. The clean Notebook counterfactual destination is identical in DOM, AX and screenshot bytes. The accessibility context records a different incoming action in state_context, as it should.

142: state_0003 populated Payment CO-S004 to state_0004 Review CO-S005 via Continue to review. Visa was submitted on both paired sides. Only the payment heading changes to Mastercard; AX heading and region names follow it. The clean Mastercard control has matching masked details and identical destination DOM, AX, screenshot and extracted accessibility context. The source form and source DOM resolve the submitted brand. The seeded heading candidate is correctly recovered, but the history prompt omits the submitted number and the only vision image is Review. This is not a failed artifact contract or a demonstrated model decision. No provider was invoked.

## Offline D1 replay

Use the reviewed code revision, or the publication revision with identical benchmark/evaluation inputs. Work from a disposable repository copy with installed Python dependencies. Git archive with process-local core.autocrlf=false and core.eol=lf, including the root taxonomy JSON, eval, src and registries, passed the unmodified verify_freeze check. A default Windows CRLF checkout did not. Never reset the freeze. Point HANDOFF at the folder containing the handoff files and CHECKOUT_INPUT at the increment evidence root (or original package). Use a new directory beneath the disposable root each time. The seven original cases are not selected here. The existing two-case helper has fixed application choices and focal-state assumptions; reuse the underlying stock functions with scoped inputs, not that helper's default selection.

Run this example with Python -B from the disposable root. No stock CLI membership switch or release edit is needed.

```python
import json, hashlib, os, shutil
from pathlib import Path
from eval import d1
from eval.freeze import verify_freeze
cfg = Path(os.environ["HANDOFF"]).resolve()
source = Path(os.environ["CHECKOUT_INPUT"]).resolve()
spec = json.loads((cfg / "evaluation-handoff.json").read_bytes())
assert verify_freeze(root=d1.ROOT, path=d1.ROOT / "eval/FREEZE.json") == spec["freeze_hash"]
checks = (cfg / spec["inventory"]).read_text("utf-8").splitlines()
assert len(checks) == 430
for line in checks:
    sha, rel = line.split("  ", 1)
    assert hashlib.sha256((source / rel).read_bytes()).hexdigest() == sha, rel
scratch = d1.ROOT / "checkout-offline-replay"
scratch.mkdir(exist_ok=False)
d1.ACCEPTED = cfg / spec["membership"]
d1.RUNS = scratch / "runs"
d1.RESULTS = scratch / "results"
assert set(d1.cases()) == {x["case_id"] for x in spec["cases"]} and len(d1.cases()) == 6
for case in spec["cases"]:
    for item in case["runs"].values():
        target = scratch / item["evaluation"]
        shutil.copytree(source / item["capture"], target)
        assert not (target / "candidates/candidates.jsonl").exists()
        for f in target.rglob("*"):
            if f.is_file():
                assert f.read_bytes() == (source / item["capture"] / f.relative_to(target)).read_bytes()
d1.write_cases()
d1.link()
rows = list(map(json.loads, (d1.RESULTS / "links.jsonl").read_bytes().splitlines()))
expected = json.loads((cfg / "offline-link-review.json").read_bytes())["links"]
assert len(rows) == len(expected) == 12
for check in expected:
    row, = [l for l in rows if l["case_id"] == check["case_id"]]
    assert row["status"] == check["status"] and row["candidate_ids"] == [check["candidate_id"]]
    candidates = d1.ROOT / row["run_dir"] / "candidates/candidates.jsonl"
    record, = [x for x in map(json.loads, candidates.read_bytes().splitlines()) if x["candidate_id"] in row["candidate_ids"]]
    assert record["state_id"] == check["state"] and record["evidence_scope"] == check["scope"]
    assert record["candidate_type"] == check["type"] and record["element_refs"][0]["selector"] == check["selector"]
print("12 exact offline links; no confirmation calls")
```

Candidate IDs are run-local. Never deduplicate them across profiles. Treat gold labels as expectations, not measured outcomes. For 141, both Review states share CO-S005; only the heading in state_0005 is the linked editor. For 142, keep the prompt limitation in the results interpretation. Do not feed registry answers or extra fields into the frozen judge. No activation, approval, staging or push is implied.
