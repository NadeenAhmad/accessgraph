# AccessGraph

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10–3.12](https://img.shields.io/badge/Python-3.10%E2%80%933.12-blue.svg)](requirements-lock.txt)
[![Release](https://img.shields.io/github/v/release/NadeenAhmad/accessgraph?include_prereleases&label=Release)](https://github.com/NadeenAhmad/accessgraph/releases)
[![WCAG 2.2](https://img.shields.io/badge/WCAG-2.2-purple.svg)](https://www.w3.org/TR/WCAG22/)
[![Software DOI](https://img.shields.io/badge/Software%20DOI-10.18419%2FDARUS--6837-blue.svg)](https://doi.org/10.18419/DARUS-6837)
[![Data DOI](https://img.shields.io/badge/Data%20DOI-10.18419%2FDARUS--6843-blue.svg)](https://doi.org/10.18419/DARUS-6843)

AccessGraph detects **semantic Web accessibility violations across the states and transitions of single-page
applications (SPAs)**: page titles, headings, landmark names and labels that no longer describe what is on screen,
and buttons, links and widgets whose names promise something other than what they do. An LLM-guided explorer works
through the application within fixed bounds and records every state and transition. A judge then decides each
candidate violation from this record, using the transition as evidence where needed, so every verdict is
reproducible and traceable to the screens an auditor needs to inspect.

This repository accompanies the paper *Broken Promises: Detecting Semantic Accessibility Violations Across the
States and Transitions of Single-Page Applications*. It contains the tool, the evaluation code, all results and logs,
and the instructions to reproduce every number in the paper.

![Two violations in an online shop that only a transition reveals. Judged one screen at a time, every screen looks fine. Across transitions, AccessGraph finds an outdated dialog heading (the user pressed Remove next to Drift Parka, but the screen reader announces Remove Storm Shell) and a misleading skip link (Skip to main content loads the home page).](docs/figures/accessgraph-example.png)

<details>
<summary>Full description of the figure</summary>

The figure has three parts: a row of four screenshots, two recorded transitions below them, and two explanation
boxes at the bottom.

**Screenshots.** The four screenshots show an online shop in four states, labeled A, B, C and D from left to right.
Under each screenshot, a box lists what a screen reader announces in that state.

- *State A* has the tab title "Your bag – Shop" and the address shop.example/bag. Below the heading "Your bag" are
  two jackets: Storm Shell at €89 and Drift Parka at €129, each with a "Remove" button, followed by a total of €218
  with a "Checkout" button. The "Remove" button next to Drift Parka is outlined, marking the action the user takes.
  The screen reader announces "Remove Drift Parka, button".
- *State B* is the same bag, shaded, with a dialog. Its visible heading reads "Remove this item?", followed by the
  buttons "Cancel" and "Remove". The heading is marked 1: the screen reader announces "Remove Storm Shell from your
  bag?" while the screen shows "Remove this item?".
- *State C* is the product page of Storm Shell (tab title "Storm Shell – Shop", address shop.example/p/storm-shell).
  A focused link, "Skip to main content", is marked 2; the screen reader announces "Skip to main content, link".
- *State D* has the tab title "Home – Shop" and the address shop.example/#main. It shows the shop's home page with a
  "New season" banner and tiles for jackets, boots and bags.

**Transitions.** An arrow from state A to state B is labeled "press Remove next to Drift Parka" and carries the badge
"1 Outdated heading". An arrow from state C to state D is labeled "press Skip to main content" and carries the badge
"2 Misleading link".

**Explanation boxes.** "One screen at a time": judged alone, every screen looks fine; in B, the dialog names Storm
Shell, which is in the bag, and in C, the skip link points to #main, which exists; verdict: no violation, both
problems are missed. "Across transitions (AccessGraph)": 1, from A to B, the user pressed "Remove" next to Drift
Parka, but the dialog asks about Storm Shell, because its hidden heading was written for the first item in the bag
and never updated; 2, from C to D, "Skip to main content" loaded the shop's home page instead of moving to the
product, and the keyboard user loses their place.
</details>

## How it works

![The AccessGraph pipeline in five stages. Exploration against the live application: 1 Explore (LLM policy within fixed bounds) and 2 Record (states and change records). Judgment on the recorded evidence: 3 Propose candidates, 4 Judge (one LLM call per candidate), 5 Report.](docs/figures/accessgraph-pipeline.png)

<details>
<summary>Full description of the figure</summary>

Five numbered stages from left to right, applied to the shop example above. A strip labeled "Live application (the
SPA under test)" runs along the bottom.

- **Exploration.** *1 Explore* (LLM): a breadth-first frontier with fixed bounds; an LLM policy picks the actions to
  try, for example "Remove", and fills forms with valid and invalid values; a second pass records what untried
  controls do. *2 Record*: states A, B, C, D with change records (Δ) on the transitions A→B and C→D; the change record
  of A→B ("evidence only") shows the trigger, the button "Remove Drift Parka", and the new heading "Remove Storm Shell
  from your bag?"; per state, the DOM, a screenshot and the accessibility context are saved.
- **Judgment on the recorded evidence.** *3 Propose*: rules turn the record into candidates for the judge, for
  example the dialog heading in B with the action that opened it, and the link "Skip to main content" in C with its
  outcome C→D. *4 Judge* (LLM): one call per candidate; the dialog heading with state B alone is "no violation", with
  B and the change record "violation"; an uncertain verdict is re-judged with history, then with look-ups and three
  votes. *5 Report*: the outdated dialog heading in B, linked to the transition A→B, both screenshots and the DOM;
  re-judging with another model needs no new exploration.

A solid arrow labeled "states observed after each action" leads from the live application to Explore; a dashed arrow
labeled "read-only look-ups, uncertain verdicts only" leads to Judge. No other stage touches the live application.
</details>

## Quick start (free, about 10 minutes)

Requirements: Python 3.10–3.12, Node.js ≥ 20.19, Git. macOS and Linux shown; Windows commands are in
[docs/getting-started.md](docs/getting-started.md).

```bash
git clone https://github.com/NadeenAhmad/accessgraph.git && cd accessgraph
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt -r eval/requirements.txt   # or, for the paper's exact versions: -r requirements-lock.txt
python -m playwright install chromium

# start the demo shop (a local SPA) in a second terminal
npm ci --prefix benchmarks/local-spas/checkout-flow
npm run dev --prefix benchmarks/local-spas/checkout-flow -- --host 127.0.0.1 --port 4173

# explore it, propose candidates, judge them with a placeholder judge, write a report (no API key, no cost)
python scripts/run_accessgraph.py --url http://127.0.0.1:4173/ --out runs/demo --fake
```

The report is in `runs/demo/reports/`. The individual stages (`crawl`, `candidates`, `judge`, `report`,
`check-page`) are also available through `python accessgraph.py --help`; see [docs/getting-started.md](docs/getting-started.md).

## Run AccessGraph on your own app

```bash
export OPENROUTER_API_KEY=...        # judge and explorer: openai/gpt-6-luna via OpenRouter
python scripts/run_accessgraph.py --url http://127.0.0.1:5173/ --out runs/my-app
```

This uses exactly the configuration of the paper (`eval/freeze_params.json`): breadth-first exploration with an LLM
action policy (at most 100 states, depth 5, 5 actions per state, plus a pass that tries the remaining controls'
outcomes), and the judge with history-aware context; uncertain verdicts get follow-up evidence and are re-judged
three times. A typical app costs well under $1. **Run it on a local copy of your app:** forms are filled and
destructive actions (delete, remove, buy) are tried only on the hosts in `--allow-hosts` (default `127.0.0.1` and
`localhost`), and every write to another host is blocked. `--limit N` judges only the first N candidates.

## Reproduce the paper

Every number in the paper can be rebuilt from this repository, for free, in a few minutes:

```bash
bash scripts/setup_external.sh     # clones InterA11y (8dcf06e) and rampa-cli (df32363): labels and baseline results
python -m eval.reproduce           # rescoring + statistics; compares all 58 numbers with results/PAPER_NUMBERS.md
```

Re-running the experiments themselves needs an OpenRouter key, the apps, and time; the commands are in
[docs/evaluation.md](docs/evaluation.md), with the cost of each step. Model answers are cached, so a repeated run
with unchanged prompts costs nothing.

## Benchmark and Benchmark Explorer

**The benchmark** is a set of 304 test cases for accessibility checkers. We built five small web apps (a shop
checkout, an appointment booking, a course portal, a banking portal and a task list). In each case, we broke the
accessibility of one element on purpose. For example, a link says "Change service", but it opens the page for
changing the date and time instead. A screen reader user trusts the link and ends up somewhere else. We call the
changed app *seeded* and the unchanged app *clean*. Each case comes with the same element in the clean app, where a
checker should not report this problem. (We checked the clean apps only for the absence of each case's problem, not
for their accessibility overall.) In 39 of the 304 cases, the problem only shows when you know what the user did and
what happened next, for example where a link actually leads, or which task a confirmation dialog should name after
the user chose Delete for one task.

**The Benchmark Explorer** is a small web page that runs on your own computer. It lets you look at every case without
installing the apps:

1. Start it from the repository folder (Python 3.10 or newer); your browser opens it:
   `python scripts/benchmarks/serve_benchmark_explorer.py --port 8790`
2. **Coverage** shows how many cases there are for each app and each type of problem. Click a number to see those
   cases.
3. **Cases** lists all 304. Pick one to see the clean app on the left and the seeded one on the right: the screen
   before and after the user's action, the page code, what a screen reader reads, and an explanation of what is wrong.

Looking at the saved screens works on every computer. Starting the real apps from the Explorer currently works only
on Windows ([docs/getting-started.md](docs/getting-started.md)).

![The Explorer's Coverage page: 304 cases, 5 apps and 15 types of problem, and a table that counts the cases for each type of problem in each app.](docs/figures/explorer-coverage.png)

<details>
<summary>Full description of the Coverage page</summary>

At the top: the title "AccessGraph Benchmark Explorer" and two buttons, Coverage and Cases. Below, three numbers: 304
cases, 5 apps and 15 types of problem. Then a table: one row for each type of problem (for example, a button whose
name does not say what it does), one column for each app, and in each cell the number of cases. Clicking a number
shows those cases.
</details>

![One case in the Explorer. Left, the clean app: on the Review page, the link Change service opens the page for choosing a service. Right, the seeded app: the same link opens the page for choosing a date and time instead.](docs/figures/explorer-case.png)

<details>
<summary>Full description of the case</summary>

The case is shown in two columns: on the left the clean app, on the right the seeded one.
Each column starts with one line: the user is on the page /review and clicks "Change service". On the left, this
leads to /services; on the right, to /schedule. Below, both columns show the Review page as it looked before the
click; it is the same on both sides. At the bottom, both columns show the page after the click: on the left "Select
service", where the user can pick another service; on the right "Schedule appointment", where only the date and time
can be changed. Under each screen are links to the page code, to what a screen reader reads, and to more details.
Further down (not in the picture), the Explorer explains that the left side is fine and the right side has the
problem.
</details>

**Where the files are:** the cases, their expected answers and all saved screens are in `accessgraph-dataset/`; the
apps are in `benchmarks/local-spas/` and `extension/apps/`. How we designed, built and checked the cases:
[docs/benchmark.md](docs/benchmark.md).

## Results at a glance

| Dataset | AccessGraph | Strongest baseline (same model) | Result |
|---|---|---|---|
| InterA11y's conformance set, 394 cases (with axe-core) | F1 0.910 | InterA11y 0.826, López-Gil & Pereira 0.829 | outperforms both (adjusted p ≤ .001) |
| InterA11y's expert-labelled pages, 129 cases (with axe-core) | F1 0.907 | InterA11y 0.920 | comparable (adjusted p = .61) |
| W3C ACT test cases, 7 rules | F1 0.97 | Rampa + Gemma 0.67 | outperforms (adjusted p = .002) |
| Rampa's corrupted pairs, 51 | 50 told apart | Rampa + Gemma 36 | outperforms (adjusted p = .002) |
| Our benchmark: 35 transition-dependent cases (seeded, five SPAs) | recall 90.5% (mean of 3 runs) | InterA11y 13.3% | outperforms (adjusted p < .01) |
| Our benchmark: 265 state-local cases | recall 93.5% (mean of 3 runs) | InterA11y 86.0% (on the 129 cases it covers) | comparable (adjusted p = .15) |
| Our benchmark: 288 unmodified counterparts | false alarms 0.5% (mean of 3 runs) | InterA11y 2.0% | no significant difference |
| 10 real open-source SPAs | 52 of 62 violation findings confirmed by labellers; precision 0.79 (weighted, 95% CI 0.66 to 0.91) | | estimated 71% of confirmed violations beyond the initial state, 38% depend on a transition |

These results are for the 300 cases of benchmark release 1.0; release 1.1.0 adds four cases (see
[accessgraph-dataset/README.md](accessgraph-dataset/README.md)).

Full tables, confidence intervals and per-run results: [results/README.md](results/README.md).

## Data

Software and data are archived on DaRUS, the University of Stuttgart's data repository: the software at
[doi:10.18419/DARUS-6837](https://doi.org/10.18419/DARUS-6837), and the benchmark with the recordings and results of all experiments at
[doi:10.18419/DARUS-6843](https://doi.org/10.18419/DARUS-6843). Recordings that are too large for Git are also
[GitHub release assets](https://github.com/NadeenAhmad/accessgraph/releases): the explorations of the ten real SPAs,
the recordings of the W3C ACT and Rampa pages, and the expert review material. What each file holds, and what is not
included and where its owners publish it (InterA11y's datasets, the W3C ACT test cases, Rampa's pairs): [docs/data.md](docs/data.md).

## Expert review of the real SPAs

The ten real SPAs have no ground truth, so labellers with a background in Web accessibility research label a
stratified sample of AccessGraph's findings (161 items) on a review website: https://a11y-review-4u8202.netlify.app
(answering needs a personal link). One labeller labels all items and three others label the same 29, for agreement.
Each item shows the screens before and after the user's action, replayed in the running app, with a short video.
The labeller first answers without seeing AccessGraph's verdict; then the verdict is shown and they say whether they
agree. Protocol: [docs/evaluation.md](docs/evaluation.md#d5-real-spas-and-the-expert-review). AccessGraph's per-item
verdicts on these items are published after the review ends, so that reviewers cannot look them up.

## Repository layout

| Path | Contents |
|---|---|
| `src/` | AccessGraph: exploration and recording (`crawler/`), candidates, judge and reports (`analysis/`) |
| `scripts/` | `run_accessgraph.py` (paper configuration on any app), `setup_external.sh`, benchmark tools |
| `eval/` | Evaluation code for every dataset, statistics, the frozen configuration (`FREEZE.json`, `freeze_params.json`), the review site (`d5_site/`) |
| `results/` | Final results, tables and statistics per dataset; `PAPER_NUMBERS.md` lists every number in the paper |
| `logs/` | Run log and cost ledger of all model calls |
| `accessgraph-dataset/` | The released benchmark dataset: cases, annotations and recorded evidence |
| `benchmarks/`, `extension/` | The benchmark applications, case registries, capture scripts and tests; the Benchmark Explorer's fixtures |
| `docs/` | Setup, architecture, taxonomy, benchmark, evaluation protocol and data description |
| `tests/`, `eval/tests/` | Tests of the tool and of the evaluation harness |

## Development history

AccessGraph was first developed in [andrekn-do/accessgraph-semantic-a11y](https://github.com/andrekn-do/accessgraph-semantic-a11y),
which holds the full development history, including the earlier thesis version of the tool and of the benchmark.
This repository is the cleaned release for the paper: the final version of the tool, its evaluation, results and
logs.

## Status

Done: the benchmark and its results (D1, [results/d1/](results/d1/)), and the expert-confirmed numbers for the real
SPAs ([results/d5/RQ4.md](results/d5/RQ4.md)). Still to come: two more labellers for the real SPAs, and then
AccessGraph's per-item verdicts on the real SPAs. See [TODO.md](TODO.md).

## License

Code: [MIT](LICENSE). The benchmark (`accessgraph-dataset/`) and the data in the archive: CC BY 4.0 (the recorded applications keep their own licences; see
[docs/data.md](docs/data.md)).
