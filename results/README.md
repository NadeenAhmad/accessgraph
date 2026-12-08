# Results

Final results of the paper's experiments. `python -m eval.reproduce` rebuilds the tables and statistics from these
files and checks every number against `PAPER_NUMBERS.md`.

| File | Contents |
|---|---|
| `PAPER_NUMBERS.md` | Every number reported in the paper, with its key |
| `d2/COMBINED.md` | D2 (InterA11y's datasets, all cases as released): AccessGraph alone, axe-core alone, and AccessGraph + axe-core per run, with InterA11y for comparison (P, R, F1, TP, FP, FN) |
| `d2/SCORES-full.md` | All systems on D2, scored with InterA11y's own scorer |
| `d2/STATS-full-axe.md`, `stats-full-axe.json` | D2 differences of AccessGraph + axe-core vs InterA11y and López-Gil & Pereira: bootstrap CIs, permutation tests, Holm-adjusted p |
| `d2/STATS-full.md`, `d2/STATS.md` | The same for AccessGraph alone, on all cases and on the semantic cases only (further analysis) |
| `d2/predictions/` | AccessGraph's prediction for every D2 case, three runs per set |
| `d2/scope.csv` | Which D2 cases are semantic (name present, decided from the accessibility tree without labels) |
| `d2/parse-*-full/` | InterA11y's scorer output for all systems |
| `d2/logs/` | Logs of the three runs per set |
| `d3d6/SCORES.md`, `scores.json` | D3 (W3C ACT) and D6 (Rampa's pairs): every tool, both readings |
| `d3d6/STATS.md`, `stats.json` | AccessGraph vs Rampa + Gemma: bootstrap CIs, permutation test, McNemar, Holm |
| `d3d6/raw/` | AccessGraph's verdicts per page; `pairs.json`, `pages.json` list the pairs and pages |
| `d5/SUMMARY.md`, `summary.json` | Real SPAs: states, transitions, candidates, judged sample, verdict shares (weighted) |
| `d5/sample.csv`, `population.json` | The stratified sample of 600 candidates and the strata sizes |
| `d5/RQ4.md` | Real SPAs, expert-confirmed: precision of AccessGraph's violation verdicts (overall, by direction), negative predictive value, shares of confirmed violations beyond the initial state and depending on a transition, labeller agreement (aggregate numbers) |
| `d5/axe/SUMMARY.md` | axe-core 4.14.0 on the recorded state of every confirmed violation (aggregate) |
| `d1/REPORT.md`, `report.json` | D1 (our benchmark: 300 seeded violations in five applications and 288 unmodified counterparts): recall and false alarms of every system for state-local and forward transition-dependent cases, AccessGraph minus each baseline with bootstrap CIs and Holm-adjusted permutation tests, and the repeatability of three AccessGraph runs |
| `d1/cases.csv`, `gold.csv`, `links.jsonl` | The 300 cases (type, transition dependence, direction), the gold rows (a seeded violation and its counterpart), and the candidates linked to each row |
| `d1/predictions/` | AccessGraph's verdict for every gold row, three runs |
| `d1/forward-isolated/` | AccessGraph with isolated context (no history) on the forward transition-dependent cases |
| `d1/vlm_batch.csv`, `accessguru.csv`, `intera11y_plus.csv`, `rampa.csv`, `d1/raw/` | The baselines on the recorded states: one row per case (Rampa: per reading), and their raw outputs |
| `d1/rule_tools/` | axe-core, Alfa, QualWeb, IBM Equal Access and Pa11y on the recorded states (records and one row per case) |
| `d1/explore/reach.json` | For every case, whether the LLM-guided and the breadth-first crawl reached its evidence state |
| `d1/acquisition.jsonl`, `d1/logs/` | The capture log (12 Checkout counterparts could not be captured) and the logs of every D1 step |

AccessGraph's per-item verdicts on the D5 sample, the expert labels and the cached model answers are added after
the expert review (see `../TODO.md`). Run and cost logs: `../logs/`.
