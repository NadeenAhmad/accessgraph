# Benchmark (D1)

Our benchmark has 300 semantic Web accessibility violations seeded into five working single-page applications
built with React: a checkout flow (107 cases), a booking scheduler (49), a course portal (70), a finance portal (57)
and a task manager (17). The cases cover all fifteen types; 35 are transition-dependent (misleading controls: 17
buttons, 13 links, 5 widgets) and 265 state-local. Each case is paired with the same element in the same state of the
unmodified application as its counterpart without a violation (288 counterparts; for 12 checkout cases the
unmodified application does not reach the evidence state). It is used for RQ1 (transition-dependent violations
against single-state methods) and RQ3 (LLM-guided against breadth-first exploration).

Each case was designed before it was implemented (violation type, correct baseline, seeded change, path to the
violating state, a reason why it is clear rather than borderline), contains a single fault in valid markup, and was
approved by an author. It is captured with and without its seed, checked by a per-case test, and compared
automatically with its unmodified capture. Two authors labelled together whether each case is transition-dependent.
The accepted release is `benchmarks/accepted-datasets/accessgraph-300-v1.json`; the packaged dataset with its
evidence is `accessgraph-dataset/`.

How a case is built and validated: [implementing benchmark cases](benchmarks/implementing-benchmark-cases.md) and the
[controlled benchmark guide](benchmarks/controlled-benchmark-guide.md). The apps live in `benchmarks/local-spas/`, the
expected evidence per case in `benchmarks/registry/`; `python scripts/benchmarks/serve_benchmark_explorer.py` opens
the Benchmark Explorer, which shows any case, seeded and unmodified, with its evidence.
