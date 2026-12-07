# D5 / RQ4: expert-confirmed results (adjudicated labels)

Items: 161 (62 violation verdicts, 99 others: {'no_violation': 94, 'uncertain': 5}). Final labels: {'no_violation': 100, 'violation': 56, 'cannot_tell': 5}.

| Measure | Weighted to all candidates | Unweighted | 95% CI (weighted, bootstrap) |
|---|---|---|---|
| Precision of violation verdicts | 0.794 | 0.839 (52/62; 0 can't tell) | 0.661-0.911 |
| Precision, the excluded read-aloud item counted as a false positive | | 0.825 (52/63) | |
| Precision, state-local | 0.764 | 0.794 (27/34) | |
| Precision, backward | 0.887 | 0.923 (24/26) | |
| Precision, forward-button/widget | 0.500 | 0.500 (1/2) | |
| Negative predictive value (other verdicts) | 0.958 | 0.957 (90/94; 5 can't tell) | 0.907-0.993 |

Confirmed violations: 56 (52 among AccessGraph's violation verdicts, 4 among its other verdicts = missed).
- Among the confirmed violations, weighted to all candidates: 71.2% lie at depth 1 or more, 37.9% depend on a transition.
- Among confirmed violation verdicts only (unweighted): depth >= 1: 36/52; by direction {'state-local': 27, 'backward': 24, 'forward-button/widget': 1}.

Agreement on the 29 items every labeller answered (blind answers, 3 categories):
- main vs shared1: Cohen's kappa 0.347; same answer 19/29
