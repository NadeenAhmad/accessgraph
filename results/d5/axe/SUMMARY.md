# D5: axe-core on the confirmed violations

axe-core 4.14.0 (the version in Rampa's harness, as in D3/D6), default rules, on the recorded screen of each item (eval/d5_axe.py). Items: the D5 study items whose final expert label (after adjudication) is a violation: 56. Element items count results on the judged element or inside it; page-level items (title, language) count results anywhere on the page.

| What axe-core reports | Items |
|---|---|
| same criterion: failure | 0 |
| same criterion: needs review | 1 |
| other criterion or best practice only | 8 |
| nothing | 47 |

| Type | same criterion: failure | same criterion: needs review | other criterion or best practice only | nothing |
|---|---|---|---|---|
| aria-state-mismatch (1) | 0 | 0 | 0 | 1 |
| autocomplete-purpose-mismatch (3) | 0 | 0 | 0 | 3 |
| button-label-mismatch (2) | 0 | 0 | 0 | 2 |
| form-label-mismatch (1) | 0 | 0 | 1 | 0 |
| heading-not-descriptive (3) | 0 | 0 | 1 | 2 |
| image-alt-not-descriptive (7) | 0 | 0 | 0 | 7 |
| landmark-purpose-mismatch (7) | 0 | 0 | 4 | 3 |
| lang-mismatch (1) | 0 | 0 | 0 | 1 |
| link-text-mismatch (13) | 0 | 0 | 2 | 11 |
| page-title-not-descriptive (16) | 0 | 0 | 0 | 16 |
| widget-label-purpose-mismatch (2) | 0 | 1 | 0 | 1 |

Rules with a result on a judged element (any criterion): color-contrast 19, image-redundant-alt 3, aria-valid-attr-value 3, button-name 3, label-content-name-mismatch 2, aria-prohibited-attr 1, empty-heading 1, image-alt 1
