# Backward-transition cohort: evaluation handoff

Status: independently reviewed technical evidence assembled for branch publication; maintainer reference approval remains pending. This is a separate seven-case cohort, not a modification of dataset 1.0.1. This handoff supersedes the earlier preparation status and local output-location examples in the historical README.

## Review results

The real artifact validator independently returned 7 PASS, 0 FAIL and 0 INSUFFICIENT_EVIDENCE. All original and replacement run inventories match. The two new cases use the actual preceding action, rather than a guessed destination identity:

| Case | Recorded interaction and fault |
| --- | --- |
| tm-sem-115 | Delete Review consent wording, but the dialog heading names Prepare slide outline. Both variants delete the intended task. |
| cp-sem-074 | Enroll in Visual Design Foundations, but the confirmation heading names Data Analysis Basics. The selected course is preserved by the implementation. |
| tm-sem-005 | Completed-empty heading incorrectly says No active tasks. |
| tm-sem-006 | Completed-empty page title retains the Delete Archive crawl notes wording. |
| tm-sem-010 | Completed-empty illustration says No active tasks illustration. |
| tm-sem-015 | Delete confirmation button says Save changes, but still deletes the task. |
| cp-sem-066 | Save and continue saves the details but remains on Step 1. |

Both cp-sem-066 references pass technical and independent evidence review. One observes a natural Save and continue transition to Step 2. The other is an independent clean initialization of saved Step 1 details via catalogue navigation and form filling; it does not represent a successful Save and continue action. Both complete DOM/AX comparisons pass. Maintainer reference approval remains pending.

## Branch payload

The final combined package is stored under `extension/artifact_validation/backward-transition-v1/evidence/`, preserving the relative paths in [combined-evidence.sha256](combined-evidence.sha256). The exact inventory is 250 files (19,903,800 bytes):

- `cases/`: 211 files covering fourteen runs, including their two states, screenshots, DOM, AX, accessibility context, graph, transitions, run and source provenance, and Task Manager acquisition records.
- `references/`: 30 files covering the two independent runs, including reference-capture metadata.
- `recapture-composition.json`: selected run origins and acquisition identities.
- `validation-summary.json` and `validation-reports/*.json`: eight original final validation records.

The [capture plan](capture-plan.json), [recapture plan](cp-sem-066-recapture.json), seven contracts, [validation manifest](validation-manifest.json), [reference recipes](cp-sem-066-reference-recipes.json), graph requirements, graph inventory, scoped tracker, [membership](cohort-membership.json), [evaluation mapping](evaluation-handoff.json), application implementations and registries are already in the development history. Do not duplicate them. Include this handoff, the checksum inventory, and the scoped `.gitattributes` with the payload. Before any commit, require the exact 250-file inventory and verify the actual staged blobs against its hashes. Do not add a second copy of the rejected original package, dependencies, dist, generated candidate/score results or local logs.

The fourteen retained runs were acquired at `8db8a7c4f1a27340b400cec191ca6b59e6b8afb2` (tree `ce289b051d033426cef1ad9a56ea74abb8503c81`). The two cp-sem-066 replacement runs were acquired at `a7a65acb678faeacd98a5818d72f8c06900cba51` (tree `3ab323d14804cd6bfb81901dcf718e0ff8e7bb06`). Their application source, dependency and build identities agree with the original acquisition. Historical absolute paths and localhost URLs embedded in original records are provenance, not input locations; leave them byte-identical. The original rejected package and failure reports remain local and unaltered.

## Checkout and integrity

Use the development branch containing this payload. For offline evaluation, make a fresh checkout with repository-local `core.autocrlf=false` and `core.eol=lf`, then run `python -B -m eval.freeze --verify`. The exact-byte export of the correction commit passed this check (all 131 frozen files). The existing `.gitattributes` for the published dataset remains unchanged. The new cohort-specific attributes preserve the raw evidence and pinned configuration bytes regardless of checkout platform.

For technical artifact validation, use a separate checkout with repository-local `core.autocrlf=true` and `core.eol=crlf`, to reproduce the actual acquisition application's raw bytes. Read-only Git checkout-filter verification reproduced all 25 Task Manager and 46 Course Portal source file hashes with those settings. Verify each against its acquisition provenance record; a different application byte inventory is not interchangeable. The initialized-reference source guard checks the raw content digest, not only the Git tree. An exact-LF evaluation checkout is therefore not the capture-source identity. Do not change global Git settings, normalize the published data, or bypass the source guard.

From either checkout, verify the payload in place before use:

```python
from hashlib import sha256
from pathlib import Path

cohort = Path('extension/artifact_validation/backward-transition-v1')
package = cohort / 'evidence'
expected = dict((line.split('  ', 1)[1], line.split('  ', 1)[0])
                for line in (cohort / 'combined-evidence.sha256').read_text('utf-8').splitlines())
actual = {p.relative_to(package).as_posix(): sha256(p.read_bytes()).hexdigest()
          for p in package.rglob('*') if p.is_file()}
if len(expected) != 250 or actual != expected:
    raise RuntimeError('Unexpected evidence inventory or bytes')
```

From the capture-source-compatible checkout, run the existing validator using only repository-relative inputs (shown in PowerShell):

```powershell
$c = 'extension/artifact_validation/backward-transition-v1'
$out = "$c/evidence"
python -B -m extension.tools.validate_artifact_contracts `
  --manifest "$c/validation-manifest.json" --expected-cohort "$c/cohort-membership.json" `
  --artifact-root $out --graph-reference-root "$out/references" `
  --graph-recipes "$c/cp-sem-066-reference-recipes.json" `
  --graph-requirements "$c/graph-validation-requirements.json" `
  --tracker "$c/cohort-tracker.csv" --graph-inventory "$c/graph-inventory.json"
```

Require seven PASS and both references PASS. Do not write new reports into the published evidence directory. The original artifact validation passed in the reviewed capture-source checkout; a fresh recipient checkout must verify its own source bytes before reproducing it.

## Available offline evaluation procedure

The unmodified D1 CLI has no separate cohort or run-root option. Its default membership remains the published 300 cases. Running `eval.d1 acquire` would recapture the wrong scope. Do not modify the published accepted membership or the frozen tool. Nadeen must authorize the process-local input selection below, or identify her preferred supported cohort entry point.

The existing offline linker was tested using an exact-byte temporary source export and copies of all fourteen paired runs. The freeze verification passed; D1 produced seven seeded and seven clean gold rows, with all fourteen run locations found. Both new cases linked to the destination H2 with `evidence_scope=incoming` and the correct preceding action. cp-sem-066 and tm-sem-015 also recovered through the normal matcher; tm-sem-005 and tm-sem-006 linked through the existing element fallback. All linked candidates and corresponding clean twins were in the intended focal states. The one unresolved automatic link is tm-sem-010 (see below). No model calls were made.

After the payload is published and checked, run the following from the fresh exact-byte evaluation checkout, with the frozen Python dependencies installed. This uses the already committed mapping and the existing D1 functions; it writes only to fresh evaluation copies and separate results.

```python
import json
import shutil
from hashlib import sha256
from pathlib import Path
from eval import d1
from eval.freeze import verify_freeze

verify_freeze(root=d1.ROOT, path=d1.ROOT / 'eval/FREEZE.json')
cohort = d1.ROOT / 'extension/artifact_validation/backward-transition-v1'
package = cohort / 'evidence'  # verify combined-evidence.sha256 first
mapping = json.loads((cohort / 'evaluation-handoff.json').read_bytes())
d1.ACCEPTED = cohort / mapping['membership']
d1.RUNS = d1.ROOT / mapping['run_root']
d1.RESULTS = d1.ROOT / mapping['result_root']
if d1.RUNS.exists() or d1.RESULTS.exists():
    raise RuntimeError('Use fresh cohort-specific run and result directories')
if set(d1.cases()) != {c['case_id'] for c in mapping['cases']}:
    raise RuntimeError('Unexpected cohort membership')
for case in mapping['cases']:
    for pair in case['runs'].values():
        source, target = package / pair['capture'], d1.ROOT / pair['evaluation']
        shutil.copytree(source, target)
        for path in source.rglob('*'):
            if path.is_file() and sha256(path.read_bytes()).digest() != sha256((target / path.relative_to(source)).read_bytes()).digest():
                raise RuntimeError(f'Copy mismatch: {path.relative_to(source)}')
d1.link()
```

Verify copied run inventories against the published checksums (or their per-run source-provenance inventory) before linking. The regenerated `gold.csv` and `links.jsonl` are separate cohort results, not a new official D1 release. Review candidate/edge links before any later judging. Do not publish temporary candidates, scores or model outputs as ground truth. Independent crawler coverage must remain separate from this scripted/offline evidence experiment.

## One automatic linkage limitation and maintainer decisions

- tm-sem-010 has the correct captured image, visible target, seeded alt and accessible name. The frozen candidate builder emits the correct image candidate. However, the existing registry requires a direct `data_testid` attribute in the evidence item, which is absent in this extractor's image record. Its `raw_html` contains the ID but the frozen exact-attribute matcher does not consult it. The scorer reports `evidence_missing`, and D1's element-based fallback has no matched evidence ID, leaving the seeded and clean rows without links. This is an evidence-to-registry matching limitation, not missing capture or candidate generation. Do not silently relink or count it as a new semantic result. Nadeen should choose whether to retain the observed automatic outcome or authorize an independently reviewed metadata-only mapping correction (a testid selector hint is supported by the existing matcher). No change is made to the registry now.
- Nadeen should confirm the independent reference records, the separate seven-case cohort and the intended evaluation/reporting protocol, including the process-local D1 inputs and handling of the tm-sem-010 limitation. Paid judging is a separate authorization using the existing frozen judge and isolated cohort result/cache/ledger paths.
- The historical Task Manager import README discrepancy remains outside scope. It does not block the captured artifact validation or offline linking, but still prevents a fully passing historical import-inventory test.

No LLM evaluation, publication or activation is authorized by this handoff document.
