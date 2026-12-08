# Remaining before the final release

## Benchmark Explorer

- [ ] Three Explorer tests still expect the case list and registry of 5 November (`test_case_metadata.py`, two tests;
  `test_explorer_session.py::test_all_implemented_booking_cases_have_supported_functional_states`); update them to
  the accepted release. Three browser and local-server tests fail on macOS (`test_coverage_browser.py`,
  `test_explorer_server.py`, two tests); they fail on the pushed branch as well.

## After the expert study (D5)

The tool's per-item D5 verdicts and the saved model answers stay **out of the public repository until the experts have finished**; otherwise a labeller could look them up. They go into the data archive afterwards:

- [ ] Two more labellers on the 29 shared items; then the agreement across all labellers (Fleiss' κ, Cohen's κ per pair).
- [ ] Publish the D5 verdicts (`results/d5/verdicts.csv`), the expert labels, and the answer cache in the data archive.
- [ ] Take the review site down.

## Release

- [ ] Publish the two DaRUS records (software doi:10.18419/DARUS-6837, benchmark doi:10.18419/DARUS-6843); their DOIs resolve only after publication.
- [ ] Final data (D5 verdicts, expert labels, answer cache): add to the DaRUS dataset as a new version after the expert study.
- [ ] Add the paper's citation to `README.md` once it is published; tag the final release.
