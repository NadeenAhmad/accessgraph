# Remaining before the final release

## For Andre: add the benchmark (D1)

- [ ] Put the benchmark apps and cases under `benchmarks/` exactly as in the original repository (`benchmarks/local-spas/`, `benchmarks/registry/`, `benchmarks/dataset-manifest.json`), including the extension apps (course portal, finance portal, task manager), the capture harness (`scripts/benchmarks/`, `extension/`) and the capture tests.
- [ ] Run the checks before pushing: `python -m pytest tests` and `ACCESSGRAPH_EXTENSION_TESTS=1 python -m pytest extension/tests`.
- [ ] Push to `main` of https://github.com/NadeenAhmad/accessgraph with your own name, in one or a few commits, and describe what was added in the commit message.
- [ ] Update the benchmark numbers in `README.md` (number of apps and cases) and in `docs/benchmark.md`.
- [ ] Do not change `src/`, `eval/` or `results/`. The D1 evaluation has been run on the dataset's accepted release at commit `d98f636a` of the dataset repository (`benchmarks/accepted-datasets/accessgraph-300-v1.json`, 300 cases; `eval/d1.py`): add the benchmark exactly as at that commit, so that the results in `results/d1/` can be reproduced.

## After the expert study (D5)

The tool's per-item D5 verdicts and the saved model answers stay **out of the public repository until the experts have finished**; otherwise a labeller could look them up. They go into the data archive afterwards:

- [ ] Two more labellers on the 29 shared items; then the agreement across all labellers (Fleiss' κ, Cohen's κ per pair).
- [ ] Publish the D5 verdicts (`results/d5/verdicts.csv`), the expert labels, and the answer cache in the data archive.
- [ ] Take the review site down.

## Release

- [ ] D1 captures (`runs/w4a-d1`, about 2.7 GB) and the baselines' working files: into the data archive with the final data.
- [ ] Final data (D1, D5 verdicts, expert labels, answer cache): publish as a **new version of the same Zenodo record** ("New version" on the record page), so the all-versions DOI in `README.md` stays valid; the same files as GitHub release assets (each at most 2 GB).
- [ ] Add the paper's citation to `README.md` once it is published; tag the final release.
