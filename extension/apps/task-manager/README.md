# Task Manager Local SPA Benchmark

Task Manager is a controlled local React SPA used to validate AccessGraph state acquisition and offline semantic analysis. Its default configuration is the clean benchmark baseline; controlled semantic seeds are activated only through the dedicated evaluation profile.

Current benchmark references:

- [Semantic seeded variants](../../../docs/benchmarks/semantic-seeded-variants.md)
- [Machine-readable seed expectations](../semantic-seed-expectations.json)
- [Task Manager workflow/state specification](../../../docs/benchmarks/local-spa-workflow-state-spec.md)

For seed or workflow changes, start here, then inspect `src/utils/semanticVariants.js`, `src/App.jsx`, the relevant `src/components/*` file, `../semantic-seed-expectations.json`, `../../../scripts/benchmarks/run_task_manager_scripted_smoke.py`, and [Adding A Controlled Benchmark Seed](../../../docs/benchmarks/adding-a-benchmark-seed.md).

## Benchmark Roles

### Clean Baseline

With no semantic profile enabled, the app provides stable local workflow states without the controlled seeded mutations. This default configuration is used for ordinary crawler checks and clean-baseline sanity checks.

The clean baseline does not assert that every possible semantic accessibility issue is absent. It means that the registered controlled seeds are not active.

### Opt-In Seeded Profile

The final `task-manager-evaluation-v1` profile activates nine controlled expected seeded violations. They cover:

- `ambiguous-heading`
- `button-label-mismatch`
- `color-only-distinction`
- `incorrect-semantic-tag`
- `illogical-focus-order`
- `link-text-mismatch`
- `page-title-not-descriptive`

The final controlled run recovers `9/9` registered Task Manager evaluation seeds. This is candidate recovery, not LLM judgment or human judgment. The cases are controlled recovery fixtures; some also test evidence packaging or model interpretation.

### Additional Profiles

`task-manager-evaluation-controls-v1` is a near-miss/control profile and is not
part of the 30-seed evaluation denominator. `task-manager-semantic-eval-v1`
through `task-manager-semantic-eval-v4`, `task-manager-button-label-purpose-v1`,
`task-manager-lang-mismatch-reverse-v1`, `task-manager-tm010-evaluation-v1`,
and other single-purpose profiles are historical calibration, refinement,
debugging, or regression profiles retained for traceability.

## Implemented Workflow Coverage

The default app supports:

- `TM-S0` all-tasks route;
- `TM-S1` active-tasks route;
- `TM-S2` completed-tasks route;
- in-memory fixture data and deterministic route filters;
- completion checkboxes;
- create dialog open/cancel, validation, and create success;
- edit dialog open/cancel;
- delete dialog open/cancel;
- scripted delete confirmation and delete-to-empty workflows;
- stable `data-testid` selectors and fixed layout.

Routes:

- `/tasks`
- `/tasks/active`
- `/tasks/completed`

Destructive delete confirmation is exercised by the scripted runner rather than assumed to be part of ordinary bounded crawling. The ordinary crawler policy is not changed for the benchmark.

## Run The App

```powershell
cd benchmarks/local-spas/task-manager
npm install
npm run build
npm run dev
```

## AccessGraph Acquisition

Ordinary configured crawl:

```powershell
python accessgraph.py crawl --config crawler_config.json
```

Deterministic clean scripted acquisition with normalized AccessGraph artifacts:

```powershell
python scripts/benchmarks/run_task_manager_scripted_smoke.py --write-normalized-run
```

Opt-in seeded acquisition:

```powershell
python scripts/benchmarks/run_task_manager_scripted_smoke.py `
  --semantic-profile task-manager-evaluation-v1 `
  --write-normalized-run
```

The scripted runner captures the interaction sequences needed for validation, including create validation/success, active-task completion, delete confirmation, and the completed empty state. It converges at the same neutral artifact boundary used by offline candidate generation.

## Normalized Artifacts

With `--write-normalized-run`, the focused/scripted runner writes a crawl-compatible run containing:

- `run_metadata.json`
- `graph.json`
- `transitions.json`
- `states/state_XXXX/dom.html`
- `states/state_XXXX/screenshot.png`
- `states/state_XXXX/metadata.json`
- optional `states/state_XXXX/aria_snapshot.json`
- `states/state_XXXX/accessibility_context.json`

These artifacts contain acquired state facts and neutral accessibility-relevant observations. Candidate generation happens offline and emits hypotheses. LLM judgment is a later offline pipeline stage; human review is a separate evaluation activity around pipeline outputs. Seed expectations remain in the private benchmark registry and scorer inputs rather than normal crawl, evidence, or candidate artifacts.

## Remaining App Scope

The following workflow behavior is still outside the current benchmark fixture:

- edit-save success;
- asynchronous create pending state;
- asynchronous delete pending state.

These omissions do not make the existing clean or seeded profiles incomplete for their registered evaluation cases.
