| Model | Val F1 macro | Val recall (failure) | Val precision (failure) | Val AP | Val ROC-AUC | FN / TP / FP | CV F1 macro (D1) | CV AP (D1) | Fit (s) |
|---|---|---|---|---|---|---|---|---|---|
| LogisticRegression | 0.538 | 0.706 | 0.111 | 0.318 | 0.839 | 15 / 36 / 289 | 0.567 ± 0.006 | 0.424 ± 0.096 | 0.01 |
| LogisticRegression+physics | 0.568 | 0.765 | 0.137 | 0.341 | 0.882 | 12 / 39 / 245 | 0.589 ± 0.009 | 0.463 ± 0.098 | 0.02 |
| RandomForestClassifier | 0.662 | 0.784 | 0.244 | 0.443 | 0.923 | 11 / 40 / 124 | 0.699 ± 0.031 | 0.544 ± 0.116 | 0.23 |
| RandomForestClassifier+physics | 0.770 | 0.824 | 0.429 | 0.809 | 0.952 | 9 / 42 / 56 | 0.802 ± 0.034 | 0.847 ± 0.046 | 0.28 |
| XGBClassifier | 0.803 | 0.745 | 0.535 | 0.693 | 0.936 | 13 / 38 / 33 | 0.817 ± 0.033 | 0.713 ± 0.075 | 0.07 |
| XGBClassifier+physics | 0.899 | 0.804 | 0.804 | 0.844 | 0.960 | 10 / 41 / 10 | 0.896 ± 0.020 | 0.870 ± 0.036 | 0.09 |
