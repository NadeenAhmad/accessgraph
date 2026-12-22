# Backward transition cohort v1 (preparation only)

This is a separate, review-pending acquisition cohort for two approved new cases and five existing cases. It is not a production policy, approval record, or release manifest. AccessGraph 1.0.1 and its reference packages remain immutable.

## Scope

The machine-readable [capture plan](capture-plan.json) pins seven contracts, two Course Portal reference recipes and the actual reviewed application-source inventories. Fourteen benchmark runs (seven clean/seeded pairs) and two independent clean reference runs are planned. The new cases capture the source immediately before the decisive action and the destination immediately afterward. Existing Task Manager runs retain the authentic Archive deletion edge, even for the three state-local judgments.

For tm-sem-115 the canonical path is All tasks (TM-S0 -> TM-S16); the Active path (TM-S1 -> TM-S17) is supported by the benchmark runner but is not part of this contract. The confirm action is checked after the focal dialog capture without replacing the focal state. For cp-sem-074 both states are CP-S010, with separate focused names and run-local IDs. For cp-sem-066 the natural Step 2 and initialized Step 1 references are separate clean workflows; the initialized reference is not an observed successful Save and continue action.

The original five contract definitions were recovered read-only from the preserved source repository, with their original file SHA-256 recorded in the corresponding new drafts. Their original targeted mutations and case classifications are retained.

## Before capture

1. Independently review these preparation changes and contracts. In particular, verify the expected exact AX lines on the first authorized clean capture; do not widen allowances to fit seeded outputs.
2. Commit the reviewed source and preparation scope under separate authorization. The future commit and tree are deliberately not populated here.
3. Ensure locked dependencies are installed. Run the capture entry point only with the separately authorized exact commit/tree and a fresh external output directory with an existing parent.

```powershell
python -B -m extension.scripts.backward_transition_capture --capture --commit <reviewed-commit> --tree <reviewed-tree> --output D:\Thesis\checkpoint-reviews\accessgraph-backward-transition-v1
```

The entry point rejects dirty or mismatched source, checks raw tracked application bytes against the preparation pins, builds each application once, records installed dependency and build-output inventories, and verifies these identities around every run. Each completed run receives its own current-source/build provenance record, including the capture-plan digest and hashes of the run's files before the provenance record is added. Task Manager retains the original import identity separately as historical metadata; it is not the capture source. The raw-byte pins intentionally require the same reviewed checkout bytes. A differently normalized checkout requires review rather than silently accepting a new digest.

The separate initialized cp-sem-066 reference also requires a new source binding because the frozen reference validator compares its captured application source content with the current source. Both refreshed references need independent review and any required new approvals. Preserve the originals.

## Cohort validation

The [validation manifest](validation-manifest.json), [graph requirements](graph-validation-requirements.json), [inventory](graph-inventory.json), [membership](cohort-membership.json) and [tracker projection](cohort-tracker.csv) are separate, review-pending inputs. The tracker projection contains the exact seven rows from the current authoritative extension tracker; the graph loader checks all four graph-dependent rows against the scoped inventory. `remaining` denotes cases awaiting review for this cohort, not cases remaining in the historical release. The other three cases retain state-local classification. All of these inputs are pinned by the capture plan.

The tm-sem-015 trigger retains its historical type, selector, test ID, visible text, accessible name, button type and tag, with a DOM path anchored on the revised `dialog#delete-task-dialog` ID. The cp-sem-066 requirements and manifest both bind the two new recipe IDs to their respective destinations; neither asserts reference approval. The equal-destination flag for the new heading cases means equivalence after accounting for the exact declared heading delta, not raw identical headings. State selectors identify the actual observed edge, not its shared page-level canonical label.

From the capture-source checkout, use the unmodified validator:

```powershell
$c = 'extension/artifact_validation/backward-transition-v1'
$out = 'D:\Thesis\checkpoint-reviews\accessgraph-backward-transition-v1'
python -B -m extension.tools.validate_artifact_contracts `
  --manifest "$c/validation-manifest.json" --expected-cohort "$c/cohort-membership.json" `
  --artifact-root $out --graph-reference-root "$out/references" `
  --graph-recipes "$c/cp-sem-066-reference-recipes.json" `
  --graph-requirements "$c/graph-validation-requirements.json" `
  --tracker "$c/cohort-tracker.csv" --graph-inventory "$c/graph-inventory.json"
```

Before acquisition the root must not exist. The real validator must load all seven entries and resolve both cp-sem-066 reference recipes, returning exactly seven `INSUFFICIENT_EVIDENCE`, zero `FAIL` and exit 1 for the missing evidence. This verifies configuration compatibility, not artifact validity. After acquisition, require seven `PASS`, both references `PASS` and exit 0. Check the exact fourteen paired runs and two references, their per-run artifact inventories and common reviewed commit/tree/plan identities, plus consistent source/dependency/build identities per application. Review actual recorded graph/transition and focal DOM/AX evidence as well. In particular, verify real state serialization and the expanded tm-sem-015 trigger; the in-memory tests alone do not prove these output properties. The three state-local cases must retain their Archive deletion edge even though the isolation contract does not validate it. No output reports are written by this command unless `--output-dir` is supplied.

## Exact-byte evaluation checkout (after source commit)

The documented `python -B -m eval.freeze --verify` currently rejects all 131 frozen working-tree files because checkout conversion produced CRLF bytes. Their committed Git blobs match the freeze record. The read-only `git -c core.autocrlf=false -c core.eol=lf cat-file --filters HEAD:<path>` check also reproduced all 131 expected digests on the preparation base. This verifies the proposed checkout settings, not the as-yet-uncreated final checkout. Do not edit frozen files or the freeze record, or change the current checkout's Git settings.

After separately authorizing and creating the exact source commit, use a fresh local clone with checkout conversion disabled **in that clone only**. This does not fetch from GitHub or alter the development worktree. Substitute the newly reviewed commit/tree; stop on any command failure or identity mismatch.

```powershell
$source = 'D:\Thesis\accessgraph-backward-transition'
$checkout = 'D:\Thesis\accessgraph-backward-evaluation-v1'
$commit = '<reviewed-commit>'
$tree = '<reviewed-tree>'
if (Test-Path -LiteralPath $checkout) { throw 'Evaluation checkout already exists' }
git clone --local --no-hardlinks --no-checkout -c core.autocrlf=false -c core.eol=lf -- $source $checkout
if ($LASTEXITCODE -ne 0) { throw 'Local clone failed' }
git -C $checkout switch --detach $commit
if ($LASTEXITCODE -ne 0) { throw 'Checkout failed' }
if ((git -C $checkout rev-parse HEAD) -ne $commit -or (git -C $checkout rev-parse 'HEAD^{tree}') -ne $tree) {
  throw 'Unexpected evaluation checkout identity'
}
if (git -C $checkout status --porcelain=v1 --untracked-files=all) { throw 'Evaluation checkout is dirty' }
Push-Location $checkout
try {
  python -B -m eval.freeze --verify
  if ($LASTEXITCODE -ne 0) { throw 'Frozen byte verification failed' }
} finally { Pop-Location }
```

Verify all published dataset checksums in the new checkout too. Do not proceed with evaluation if the exact freeze check fails. The application raw-source pins in the capture plan intentionally bind the reviewed development checkout; a differently normalized checkout can have different application byte digests. Perform capture and artifact/reference validation in the committed, pinned capture-source checkout, then copy validated evidence to the exact-byte evaluation checkout. The initialized reference's source-content validation must run against the actual capture-source bytes. If acquisition itself must run from the exact-byte clone, independently review its application inventories and update the source pins under separate authorization first; do not silently substitute normalized bytes.

## Frozen evaluation handoff (Nadeen's decision)

The [evaluation mapping](evaluation-handoff.json) describes fourteen paired run locations, with the two independent reference runs retained for artifact validation only. The stock `python -m eval.d1 link` command selects the existing accepted 300-case source membership and `runs/w4a-d1/<app>/<configuration_id>/<side>`; it has no CLI option for a separate cohort or run root. Do not change the accepted dataset, trackers, D1 or scorer to work around that. In particular do not run `eval.d1 acquire`: it would start new captures instead of consuming this verified cohort.

The unchanged D1 module already exposes `cases()`, `_profiles()` and `link()`, whose membership and paths are read from module-level `ACCEPTED`, `RUNS` and `RESULTS`. The mapping and seven-case membership have been checked with these actual selection functions. Nadeen must approve using these process-local inputs (not an officially exposed cohort CLI), or provide her preferred supported cohort entry point. She can then copy the validated fourteen runs, without editing their evidence, to the mapped fresh run directories inside the exact-byte clone; D1 writes its candidate and score outputs there, so it must not point at the sealed capture package. For example, from that clone, after validation and authorization:

```python
import json
import shutil
from hashlib import sha256
from pathlib import Path
from eval import d1
from eval.freeze import verify_freeze

verify_freeze(root=d1.ROOT, path=d1.ROOT / 'eval/FREEZE.json')
cohort = d1.ROOT / 'extension/artifact_validation/backward-transition-v1'
package = Path(r'D:\Thesis\checkpoint-reviews\accessgraph-backward-transition-v1')
mapping = json.loads((cohort / 'evaluation-handoff.json').read_bytes())
d1.ACCEPTED = cohort / mapping['membership']
d1.RUNS = d1.ROOT / mapping['run_root']
d1.RESULTS = d1.ROOT / mapping['result_root']
if d1.RUNS.exists() or d1.RESULTS.exists():
    raise RuntimeError('Choose a fresh evaluation run and result location')
if set(d1.cases()) != {c['case_id'] for c in mapping['cases']}:
    raise RuntimeError('Unexpected cohort membership')

def verify_run(run, provenance):
    actual = sorted(
        ({'path': p.relative_to(run).as_posix(), 'size': p.stat().st_size,
          'sha256': sha256(p.read_bytes()).hexdigest()}
         for p in run.rglob('*') if p.is_file() and p != run / 'source-provenance.json'),
        key=lambda item: item['path'],
    )
    recorded = provenance['capture_artifacts']
    serialized = json.dumps(actual, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    if (actual != recorded['files'] or len(actual) != recorded['file_count']
            or sha256(serialized).hexdigest() != recorded['sha256']):
        raise RuntimeError(f'Run inventory mismatch: {run}')

for case in mapping['cases']:
    for pair in case['runs'].values():
        source, target = package / pair['capture'], d1.ROOT / pair['evaluation']
        provenance_bytes = (source / 'source-provenance.json').read_bytes()
        provenance = json.loads(provenance_bytes)
        verify_run(source, provenance)
        shutil.copytree(source, target)
        verify_run(target, provenance)
        if (target / 'source-provenance.json').read_bytes() != provenance_bytes:
            raise RuntimeError(f'Provenance copy mismatch: {target}')
d1.link()
```

Only run the snippet after checking all sixteen source inventories and reviewing the cohort. It verifies the fourteen copied run inventories before linking. `link()` uses the existing candidate builder, scorer and clean-twin linker without model calls. Require seven seeded and seven clean gold rows, matching actual run identities, focal states and the relevant candidate/edge evidence; do not invent candidate IDs or assume the link step recovers every target. The output is separate cohort results, not a new official D1 release. No `gold.csv` or `links.jsonl` can be truthfully finalized before real artifacts and candidates exist.

The frozen scorer can match destination evidence without enforcing the incoming action. Do not equate candidate recovery with backward semantic correctness. The capture plan and contract require the actual preceding trigger, with final semantic review independent of the scorer.

For subsequent judging, Nadeen must choose the separate cohort's reporting and run configuration, keeping the existing frozen model, context and metrics. The existing `eval.dev_judge` reads `gold.csv` and `links.jsonl` using its `DEV` location; its result/cache/ledger output paths also need to be isolated. Do not run any judge or paper aggregation now. This handoff addresses offline consumption only; an end-to-end independent exploration experiment is separate and must not be rescued by scripted capture evidence.

The current import-provenance README digest test is known to fail on the original committed Task Manager README. It is not used as the current-source identity for this cohort and remains unchanged. It blocks any workflow that requires a fully passing historical import-inventory test.

No artifacts, approvals, or activation records exist for this cohort yet.
