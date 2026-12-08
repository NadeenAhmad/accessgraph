# Remaining before the final release

## Benchmark Explorer

- [ ] Optional: launching the live applications from the Explorer works only on Windows (`scripts/benchmarks/explorer/live.py`); browsing works everywhere.

## After the expert study (D5)

The tool's per-item D5 verdicts and the saved model answers stay **out of the public repository until the experts have finished**; otherwise a labeller could look them up. They go into the data archive afterwards:

- [ ] Two more labellers on the 29 shared items; then the agreement across all labellers (Fleiss' κ, Cohen's κ per pair).
- [ ] Publish the D5 verdicts (`results/d5/verdicts.csv`), the expert labels, and the answer cache in the data archive.
- [ ] Take the review site down.

## Release

- [ ] Publish the two DaRUS records (software doi:10.18419/DARUS-6837, benchmark doi:10.18419/DARUS-6843); their DOIs resolve only after publication.
- [ ] Final data (D5 verdicts, expert labels, answer cache): add to the DaRUS dataset as a new version after the expert study.
- [ ] Add the paper's citation to `README.md` once it is published; tag the final release.
