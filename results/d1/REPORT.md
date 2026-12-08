# D1: results

Gold rows: 588 (Counter({'violation': 300, 'no_violation': 288})); systems: 16.

## state-local: 265 seeded violations, 257 counterparts

| System | Recall | False alarms | Covered (pos/neg) |
|---|---|---|---|
| accessguru__openai-gpt-6-luna | 0.482 | 0.008 | 257/249 |
| ag-isolated__openai-gpt-6-luna__d1-forward | nan | nan | 0/0 |
| ag-main__openai-gpt-6-luna__d1-r1 | 0.936 | 0.000 | 265/257 |
| ag-main__openai-gpt-6-luna__d1-r2 | 0.928 | 0.000 | 265/257 |
| ag-main__openai-gpt-6-luna__d1-r3 | 0.940 | 0.000 | 265/257 |
| intera11y_plus__openai-gpt-6-luna | 0.860 | 0.016 | 129/126 |
| rampa-default__openai-gpt-6-luna | 0.000 | 0.000 | 43/44 |
| rampa-judged__openai-gpt-6-luna | 0.000 | 0.000 | 43/44 |
| rampa-review__openai-gpt-6-luna | 0.233 | 0.159 | 43/44 |
| rule-alfa | 0.019 | 0.000 | 257/249 |
| rule-any | 0.062 | 0.040 | 257/249 |
| rule-axe | 0.000 | 0.000 | 257/249 |
| rule-ibm | 0.035 | 0.032 | 257/249 |
| rule-pa11y | 0.047 | 0.008 | 257/249 |
| rule-qualweb | 0.019 | 0.000 | 257/249 |
| vlm_batch__openai-gpt-6-luna | 0.572 | 0.008 | 257/249 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, recall (state-local):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 257 | +0.482 | +0.416 to +0.545 | 0.001 |
| intera11y_plus__openai-gpt-6-luna | 129 | +0.047 | +0.000 to +0.101 | 0.146 |
| rampa-default__openai-gpt-6-luna | 43 | +0.953 | +0.884 to +1.000 | 0.001 |
| rampa-judged__openai-gpt-6-luna | 43 | +0.953 | +0.884 to +1.000 | 0.001 |
| rampa-review__openai-gpt-6-luna | 43 | +0.721 | +0.581 to +0.837 | 0.001 |
| rule-alfa | 257 | +0.946 | +0.914 to +0.973 | 0.001 |
| rule-any | 257 | +0.903 | +0.864 to +0.938 | 0.001 |
| rule-axe | 257 | +0.965 | +0.942 to +0.984 | 0.001 |
| rule-ibm | 257 | +0.930 | +0.895 to +0.961 | 0.001 |
| rule-pa11y | 257 | +0.918 | +0.883 to +0.953 | 0.001 |
| rule-qualweb | 257 | +0.946 | +0.918 to +0.973 | 0.001 |
| vlm_batch__openai-gpt-6-luna | 257 | +0.393 | +0.327 to +0.455 | 0.001 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, false_alarms (state-local):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 249 | -0.008 | -0.020 to +0.000 | 1.000 |
| intera11y_plus__openai-gpt-6-luna | 126 | -0.016 | -0.040 to +0.000 | 1.000 |
| rampa-default__openai-gpt-6-luna | 44 | +0.000 | +0.000 to +0.000 | 1.000 |
| rampa-judged__openai-gpt-6-luna | 44 | +0.000 | +0.000 to +0.000 | 1.000 |
| rampa-review__openai-gpt-6-luna | 44 | -0.159 | -0.273 to -0.068 | 0.149 |
| rule-alfa | 249 | +0.000 | +0.000 to +0.000 | 1.000 |
| rule-any | 249 | -0.040 | -0.064 to -0.016 | 0.029 |
| rule-axe | 249 | +0.000 | +0.000 to +0.000 | 1.000 |
| rule-ibm | 249 | -0.032 | -0.056 to -0.012 | 0.088 |
| rule-pa11y | 249 | -0.008 | -0.020 to +0.000 | 1.000 |
| rule-qualweb | 249 | +0.000 | +0.000 to +0.000 | 1.000 |
| vlm_batch__openai-gpt-6-luna | 249 | -0.008 | -0.020 to +0.000 | 1.000 |

## forward (transition): 35 seeded violations, 31 counterparts

| System | Recall | False alarms | Covered (pos/neg) |
|---|---|---|---|
| accessguru__openai-gpt-6-luna | 0.029 | 0.000 | 35/31 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 0.086 | 0.032 | 35/31 |
| ag-main__openai-gpt-6-luna__d1-r1 | 0.914 | 0.032 | 35/31 |
| ag-main__openai-gpt-6-luna__d1-r2 | 0.886 | 0.065 | 35/31 |
| ag-main__openai-gpt-6-luna__d1-r3 | 0.914 | 0.032 | 35/31 |
| intera11y_plus__openai-gpt-6-luna | 0.133 | 0.038 | 30/26 |
| rampa-default__openai-gpt-6-luna | 0.000 | 0.000 | 35/31 |
| rampa-judged__openai-gpt-6-luna | 0.000 | 0.000 | 35/31 |
| rampa-review__openai-gpt-6-luna | 0.000 | 0.000 | 35/31 |
| rule-alfa | 0.000 | 0.000 | 35/31 |
| rule-any | 0.000 | 0.000 | 35/31 |
| rule-axe | 0.000 | 0.000 | 35/31 |
| rule-ibm | 0.000 | 0.000 | 35/31 |
| rule-pa11y | 0.000 | 0.000 | 35/31 |
| rule-qualweb | 0.000 | 0.000 | 35/31 |
| vlm_batch__openai-gpt-6-luna | 0.086 | 0.000 | 35/31 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, recall (forward (transition)):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 35 | +0.886 | +0.771 to +0.971 | 0.001 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 35 | +0.829 | +0.686 to +0.943 | 0.001 |
| intera11y_plus__openai-gpt-6-luna | 30 | +0.833 | +0.700 to +0.967 | 0.001 |
| rampa-default__openai-gpt-6-luna | 35 | +0.914 | +0.800 to +1.000 | 0.001 |
| rampa-judged__openai-gpt-6-luna | 35 | +0.914 | +0.800 to +1.000 | 0.001 |
| rampa-review__openai-gpt-6-luna | 35 | +0.914 | +0.800 to +1.000 | 0.001 |
| rule-alfa | 35 | +0.914 | +0.800 to +1.000 | 0.001 |
| rule-any | 35 | +0.914 | +0.800 to +1.000 | 0.001 |
| rule-axe | 35 | +0.914 | +0.800 to +1.000 | 0.001 |
| rule-ibm | 35 | +0.914 | +0.800 to +1.000 | 0.001 |
| rule-pa11y | 35 | +0.914 | +0.800 to +1.000 | 0.001 |
| rule-qualweb | 35 | +0.914 | +0.800 to +1.000 | 0.001 |
| vlm_batch__openai-gpt-6-luna | 35 | +0.829 | +0.686 to +0.943 | 0.001 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, false_alarms (forward (transition)):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 31 | +0.032 | +0.000 to +0.097 | 1.000 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 31 | +0.000 | +0.000 to +0.000 | 1.000 |
| intera11y_plus__openai-gpt-6-luna | 26 | +0.000 | +0.000 to +0.000 | 1.000 |
| rampa-default__openai-gpt-6-luna | 31 | +0.032 | +0.000 to +0.097 | 1.000 |
| rampa-judged__openai-gpt-6-luna | 31 | +0.032 | +0.000 to +0.097 | 1.000 |
| rampa-review__openai-gpt-6-luna | 31 | +0.032 | +0.000 to +0.097 | 1.000 |
| rule-alfa | 31 | +0.032 | +0.000 to +0.097 | 1.000 |
| rule-any | 31 | +0.032 | +0.000 to +0.097 | 1.000 |
| rule-axe | 31 | +0.032 | +0.000 to +0.097 | 1.000 |
| rule-ibm | 31 | +0.032 | +0.000 to +0.097 | 1.000 |
| rule-pa11y | 31 | +0.032 | +0.000 to +0.097 | 1.000 |
| rule-qualweb | 31 | +0.032 | +0.000 to +0.097 | 1.000 |
| vlm_batch__openai-gpt-6-luna | 31 | +0.032 | +0.000 to +0.097 | 1.000 |

## all: 300 seeded violations, 288 counterparts

| System | Recall | False alarms | Covered (pos/neg) |
|---|---|---|---|
| accessguru__openai-gpt-6-luna | 0.428 | 0.007 | 292/280 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 0.086 | 0.032 | 35/31 |
| ag-main__openai-gpt-6-luna__d1-r1 | 0.933 | 0.003 | 300/288 |
| ag-main__openai-gpt-6-luna__d1-r2 | 0.923 | 0.007 | 300/288 |
| ag-main__openai-gpt-6-luna__d1-r3 | 0.937 | 0.003 | 300/288 |
| intera11y_plus__openai-gpt-6-luna | 0.723 | 0.020 | 159/152 |
| rampa-default__openai-gpt-6-luna | 0.000 | 0.000 | 78/75 |
| rampa-judged__openai-gpt-6-luna | 0.000 | 0.000 | 78/75 |
| rampa-review__openai-gpt-6-luna | 0.128 | 0.093 | 78/75 |
| rule-alfa | 0.017 | 0.000 | 292/280 |
| rule-any | 0.055 | 0.036 | 292/280 |
| rule-axe | 0.000 | 0.000 | 292/280 |
| rule-ibm | 0.031 | 0.029 | 292/280 |
| rule-pa11y | 0.041 | 0.007 | 292/280 |
| rule-qualweb | 0.017 | 0.000 | 292/280 |
| vlm_batch__openai-gpt-6-luna | 0.514 | 0.007 | 292/280 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, recall (all):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 292 | +0.531 | +0.469 to +0.592 | 0.001 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 35 | +0.829 | +0.686 to +0.943 | 0.001 |
| intera11y_plus__openai-gpt-6-luna | 159 | +0.195 | +0.126 to +0.264 | 0.001 |
| rampa-default__openai-gpt-6-luna | 78 | +0.936 | +0.872 to +0.987 | 0.001 |
| rampa-judged__openai-gpt-6-luna | 78 | +0.936 | +0.872 to +0.987 | 0.001 |
| rampa-review__openai-gpt-6-luna | 78 | +0.808 | +0.718 to +0.885 | 0.001 |
| rule-alfa | 292 | +0.942 | +0.911 to +0.969 | 0.001 |
| rule-any | 292 | +0.904 | +0.866 to +0.938 | 0.001 |
| rule-axe | 292 | +0.959 | +0.935 to +0.979 | 0.001 |
| rule-ibm | 292 | +0.928 | +0.894 to +0.955 | 0.001 |
| rule-pa11y | 292 | +0.918 | +0.884 to +0.949 | 0.001 |
| rule-qualweb | 292 | +0.942 | +0.914 to +0.966 | 0.001 |
| vlm_batch__openai-gpt-6-luna | 292 | +0.445 | +0.387 to +0.507 | 0.001 |

ag-main__openai-gpt-6-luna__d1-r1 minus baseline, false_alarms (all):

| Baseline | n | Difference | 95% CI | p (Holm) |
|---|---|---|---|---|
| accessguru__openai-gpt-6-luna | 280 | -0.004 | -0.018 to +0.007 | 1.000 |
| ag-isolated__openai-gpt-6-luna__d1-forward | 31 | +0.000 | +0.000 to +0.000 | 1.000 |
| intera11y_plus__openai-gpt-6-luna | 152 | -0.013 | -0.033 to +0.000 | 1.000 |
| rampa-default__openai-gpt-6-luna | 75 | +0.013 | +0.000 to +0.040 | 1.000 |
| rampa-judged__openai-gpt-6-luna | 75 | +0.013 | +0.000 to +0.040 | 1.000 |
| rampa-review__openai-gpt-6-luna | 75 | -0.080 | -0.160 to -0.013 | 0.712 |
| rule-alfa | 280 | +0.004 | +0.000 to +0.011 | 1.000 |
| rule-any | 280 | -0.032 | -0.057 to -0.011 | 0.166 |
| rule-axe | 280 | +0.004 | +0.000 to +0.011 | 1.000 |
| rule-ibm | 280 | -0.025 | -0.046 to -0.007 | 0.503 |
| rule-pa11y | 280 | -0.004 | -0.018 to +0.007 | 1.000 |
| rule-qualweb | 280 | +0.004 | +0.000 to +0.011 | 1.000 |
| vlm_batch__openai-gpt-6-luna | 280 | -0.004 | -0.014 to +0.007 | 1.000 |

## Repeatability: 3 runs of AccessGraph

| Group | Recall mean (SD) | False alarms mean (SD) |
|---|---|---|
| state-local | 0.935 (0.006) | 0.000 (0.000) |
| forward (transition) | 0.905 (0.016) | 0.043 (0.019) |
| all | 0.931 (0.007) | 0.005 (0.002) |

Fleiss' kappa over the 3 runs (all 588 rows, verdicts): 0.955; share of rows whose verdict changes across runs: 0.036.

