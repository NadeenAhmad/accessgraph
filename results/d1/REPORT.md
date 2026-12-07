# D1: results

Gold rows: 594 (Counter({'violation': 303, 'no_violation': 291})); systems: 16.

## state-local: 266 seeded violations, 258 counterparts

| System | Recall | False alarms | Covered (pos/neg) |
|---|---|---|---|
| accessguru__openai-gpt-6-luna | 0.481 | 0.008 | 258/250 |
| ag-isolated__openai-gpt-6-luna__d1-forward | nan | nan | 0/0 |
| ag-main__openai-gpt-6-luna__d1-r1 | 0.932 | 0.000 | 266/258 |
| ag-main__openai-gpt-6-luna__d1-r2 | 0.925 | 0.000 | 266/258 |
| ag-main__openai-gpt-6-luna__d1-r3 | 0.936 | 0.000 | 266/258 |
| intera11y_plus__openai-gpt-6-luna | 0.854 | 0.016 | 130/127 |
| rampa-default__openai-gpt-6-luna | 0.000 | 0.000 | 43/45 |
| rampa-judged__openai-gpt-6-luna | 0.000 | 0.000 | 43/45 |
| rampa-review__openai-gpt-6-luna | 0.233 | 0.156 | 43/45 |
| rule-alfa | 0.019 | 0.000 | 258/250 |
| rule-any | 0.062 | 0.040 | 258/250 |
| rule-axe | 0.000 | 0.000 | 258/250 |
| rule-ibm | 0.035 | 0.032 | 258/250 |
| rule-pa11y | 0.047 | 0.008 | 258/250 |
| rule-qualweb | 0.019 | 0.000 | 258/250 |
| vlm_batch__openai-gpt-6-luna | 0.570 | 0.008 | 258/250 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, recall (state-local):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 258 | +0.481 | +0.415 to +0.547 | 0.001 |
| intera11y_plus__openai-gpt-6-luna | 130 | +0.046 | +0.000 to +0.100 | 0.152 |
| rampa-default__openai-gpt-6-luna | 43 | +0.953 | +0.884 to +1.000 | 0.001 |
| rampa-judged__openai-gpt-6-luna | 43 | +0.953 | +0.884 to +1.000 | 0.001 |
| rampa-review__openai-gpt-6-luna | 43 | +0.721 | +0.581 to +0.837 | 0.001 |
| rule-alfa | 258 | +0.942 | +0.911 to +0.969 | 0.001 |
| rule-any | 258 | +0.899 | +0.860 to +0.934 | 0.001 |
| rule-axe | 258 | +0.961 | +0.938 to +0.984 | 0.001 |
| rule-ibm | 258 | +0.926 | +0.891 to +0.957 | 0.001 |
| rule-pa11y | 258 | +0.915 | +0.876 to +0.950 | 0.001 |
| rule-qualweb | 258 | +0.942 | +0.911 to +0.969 | 0.001 |
| vlm_batch__openai-gpt-6-luna | 258 | +0.391 | +0.329 to +0.453 | 0.001 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, false_alarms (state-local):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 250 | -0.008 | -0.020 to +0.000 | 1.000 |
| intera11y_plus__openai-gpt-6-luna | 127 | -0.016 | -0.039 to +0.000 | 1.000 |
| rampa-default__openai-gpt-6-luna | 45 | +0.000 | +0.000 to +0.000 | 1.000 |
| rampa-judged__openai-gpt-6-luna | 45 | +0.000 | +0.000 to +0.000 | 1.000 |
| rampa-review__openai-gpt-6-luna | 45 | -0.156 | -0.267 to -0.067 | 0.140 |
| rule-alfa | 250 | +0.000 | +0.000 to +0.000 | 1.000 |
| rule-any | 250 | -0.040 | -0.064 to -0.016 | 0.037 |
| rule-axe | 250 | +0.000 | +0.000 to +0.000 | 1.000 |
| rule-ibm | 250 | -0.032 | -0.056 to -0.012 | 0.104 |
| rule-pa11y | 250 | -0.008 | -0.020 to +0.000 | 1.000 |
| rule-qualweb | 250 | +0.000 | +0.000 to +0.000 | 1.000 |
| vlm_batch__openai-gpt-6-luna | 250 | -0.008 | -0.020 to +0.000 | 1.000 |

## forward (transition): 37 seeded violations, 33 counterparts

| System | Recall | False alarms | Covered (pos/neg) |
|---|---|---|---|
| accessguru__openai-gpt-6-luna | 0.027 | 0.000 | 37/33 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 0.081 | 0.030 | 37/33 |
| ag-main__openai-gpt-6-luna__d1-r1 | 0.865 | 0.030 | 37/33 |
| ag-main__openai-gpt-6-luna__d1-r2 | 0.919 | 0.061 | 37/33 |
| ag-main__openai-gpt-6-luna__d1-r3 | 0.865 | 0.030 | 37/33 |
| intera11y_plus__openai-gpt-6-luna | 0.129 | 0.037 | 31/27 |
| rampa-default__openai-gpt-6-luna | 0.000 | 0.000 | 37/33 |
| rampa-judged__openai-gpt-6-luna | 0.000 | 0.000 | 37/33 |
| rampa-review__openai-gpt-6-luna | 0.000 | 0.000 | 37/33 |
| rule-alfa | 0.000 | 0.000 | 37/33 |
| rule-any | 0.000 | 0.000 | 37/33 |
| rule-axe | 0.000 | 0.000 | 37/33 |
| rule-ibm | 0.000 | 0.000 | 37/33 |
| rule-pa11y | 0.000 | 0.000 | 37/33 |
| rule-qualweb | 0.000 | 0.000 | 37/33 |
| vlm_batch__openai-gpt-6-luna | 0.081 | 0.000 | 37/33 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, recall (forward (transition)):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 37 | +0.838 | +0.703 to +0.946 | 0.001 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 37 | +0.784 | +0.649 to +0.919 | 0.001 |
| intera11y_plus__openai-gpt-6-luna | 31 | +0.806 | +0.645 to +0.935 | 0.001 |
| rampa-default__openai-gpt-6-luna | 37 | +0.865 | +0.757 to +0.973 | 0.001 |
| rampa-judged__openai-gpt-6-luna | 37 | +0.865 | +0.757 to +0.973 | 0.001 |
| rampa-review__openai-gpt-6-luna | 37 | +0.865 | +0.757 to +0.973 | 0.001 |
| rule-alfa | 37 | +0.865 | +0.757 to +0.973 | 0.001 |
| rule-any | 37 | +0.865 | +0.757 to +0.973 | 0.001 |
| rule-axe | 37 | +0.865 | +0.757 to +0.973 | 0.001 |
| rule-ibm | 37 | +0.865 | +0.757 to +0.973 | 0.001 |
| rule-pa11y | 37 | +0.865 | +0.757 to +0.973 | 0.001 |
| rule-qualweb | 37 | +0.865 | +0.757 to +0.973 | 0.001 |
| vlm_batch__openai-gpt-6-luna | 37 | +0.784 | +0.649 to +0.919 | 0.001 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, false_alarms (forward (transition)):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 33 | +0.030 | +0.000 to +0.091 | 1.000 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 33 | +0.000 | +0.000 to +0.000 | 1.000 |
| intera11y_plus__openai-gpt-6-luna | 27 | +0.000 | +0.000 to +0.000 | 1.000 |
| rampa-default__openai-gpt-6-luna | 33 | +0.030 | +0.000 to +0.091 | 1.000 |
| rampa-judged__openai-gpt-6-luna | 33 | +0.030 | +0.000 to +0.091 | 1.000 |
| rampa-review__openai-gpt-6-luna | 33 | +0.030 | +0.000 to +0.091 | 1.000 |
| rule-alfa | 33 | +0.030 | +0.000 to +0.091 | 1.000 |
| rule-any | 33 | +0.030 | +0.000 to +0.091 | 1.000 |
| rule-axe | 33 | +0.030 | +0.000 to +0.091 | 1.000 |
| rule-ibm | 33 | +0.030 | +0.000 to +0.091 | 1.000 |
| rule-pa11y | 33 | +0.030 | +0.000 to +0.091 | 1.000 |
| rule-qualweb | 33 | +0.030 | +0.000 to +0.091 | 1.000 |
| vlm_batch__openai-gpt-6-luna | 33 | +0.030 | +0.000 to +0.091 | 1.000 |

## all: 303 seeded violations, 291 counterparts

| System | Recall | False alarms | Covered (pos/neg) |
|---|---|---|---|
| accessguru__openai-gpt-6-luna | 0.424 | 0.007 | 295/283 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 0.081 | 0.030 | 37/33 |
| ag-main__openai-gpt-6-luna__d1-r1 | 0.924 | 0.003 | 303/291 |
| ag-main__openai-gpt-6-luna__d1-r2 | 0.924 | 0.007 | 303/291 |
| ag-main__openai-gpt-6-luna__d1-r3 | 0.927 | 0.003 | 303/291 |
| intera11y_plus__openai-gpt-6-luna | 0.714 | 0.019 | 161/154 |
| rampa-default__openai-gpt-6-luna | 0.000 | 0.000 | 80/78 |
| rampa-judged__openai-gpt-6-luna | 0.000 | 0.000 | 80/78 |
| rampa-review__openai-gpt-6-luna | 0.125 | 0.090 | 80/78 |
| rule-alfa | 0.017 | 0.000 | 295/283 |
| rule-any | 0.054 | 0.035 | 295/283 |
| rule-axe | 0.000 | 0.000 | 295/283 |
| rule-ibm | 0.031 | 0.028 | 295/283 |
| rule-pa11y | 0.041 | 0.007 | 295/283 |
| rule-qualweb | 0.017 | 0.000 | 295/283 |
| vlm_batch__openai-gpt-6-luna | 0.508 | 0.007 | 295/283 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, recall (all):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 295 | +0.525 | +0.468 to +0.583 | 0.001 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 37 | +0.784 | +0.649 to +0.919 | 0.001 |
| intera11y_plus__openai-gpt-6-luna | 161 | +0.193 | +0.124 to +0.261 | 0.001 |
| rampa-default__openai-gpt-6-luna | 80 | +0.912 | +0.850 to +0.975 | 0.001 |
| rampa-judged__openai-gpt-6-luna | 80 | +0.912 | +0.850 to +0.975 | 0.001 |
| rampa-review__openai-gpt-6-luna | 80 | +0.787 | +0.700 to +0.875 | 0.001 |
| rule-alfa | 295 | +0.932 | +0.898 to +0.959 | 0.001 |
| rule-any | 295 | +0.895 | +0.858 to +0.929 | 0.001 |
| rule-axe | 295 | +0.949 | +0.922 to +0.973 | 0.001 |
| rule-ibm | 295 | +0.919 | +0.885 to +0.949 | 0.001 |
| rule-pa11y | 295 | +0.908 | +0.871 to +0.939 | 0.001 |
| rule-qualweb | 295 | +0.932 | +0.902 to +0.959 | 0.001 |
| vlm_batch__openai-gpt-6-luna | 295 | +0.441 | +0.380 to +0.498 | 0.001 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, false_alarms (all):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 283 | -0.004 | -0.018 to +0.007 | 1.000 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 33 | +0.000 | +0.000 to +0.000 | 1.000 |
| intera11y_plus__openai-gpt-6-luna | 154 | -0.013 | -0.032 to +0.000 | 1.000 |
| rampa-default__openai-gpt-6-luna | 78 | +0.013 | +0.000 to +0.038 | 1.000 |
| rampa-judged__openai-gpt-6-luna | 78 | +0.013 | +0.000 to +0.038 | 1.000 |
| rampa-review__openai-gpt-6-luna | 78 | -0.077 | -0.154 to -0.013 | 0.778 |
| rule-alfa | 283 | +0.004 | +0.000 to +0.011 | 1.000 |
| rule-any | 283 | -0.032 | -0.057 to -0.011 | 0.155 |
| rule-axe | 283 | +0.004 | +0.000 to +0.011 | 1.000 |
| rule-ibm | 283 | -0.025 | -0.046 to -0.007 | 0.462 |
| rule-pa11y | 283 | -0.004 | -0.018 to +0.007 | 1.000 |
| rule-qualweb | 283 | +0.004 | +0.000 to +0.011 | 1.000 |
| vlm_batch__openai-gpt-6-luna | 283 | -0.004 | -0.014 to +0.007 | 1.000 |

## Repeatability: 3 runs of AccessGraph

| Group | Recall mean (SD) | False alarms mean (SD) |
|---|---|---|
| state-local | 0.931 (0.006) | 0.000 (0.000) |
| forward (transition) | 0.883 (0.031) | 0.040 (0.017) |
| all | 0.925 (0.002) | 0.005 (0.002) |

Fleiss' kappa over the 3 runs (all 594 rows, verdicts): 0.953; share of rows whose verdict changes across runs: 0.037.

