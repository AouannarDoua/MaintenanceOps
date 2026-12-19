# Correspondance des identifiants de commits

> Le 2026-12-19, les lignes de co-auteur ont été retirées des messages de commits sur toutes les branches. Cette réécriture a changé **tous les identifiants de commits**. Les fichiers, les auteurs, les dates et le reste des messages sont identiques (vérifié commit par commit).

Les documents, les preuves de [evidence/](evidence/README.md), les messages de commits, les runs MLflow et les métadonnées du modèle (`git_commit` de v1, v2 et v3) ont été produits **avant** cette date : ils citent les **anciens** identifiants. Ils ne sont pas modifiés, car ce sont des preuves et le bundle v3 est protégé par SHA-256. Cette table donne le commit actuel correspondant.

Exemple : la Model Card de v3 affiche `c489feef21f9…` ; le commit actuel est `1aa399bc9e41…`.

Les commits marqués « local » appartiennent à `scenario/d-rejected`, branche non publiée.

| Ancien | Actuel | Publié | Message |
|---|---|---|---|
| `48a3992a89ed` | `f2c8df934c62` | oui | chore: bootstrap MaintenanceOps project (Python 3.12 env, structure, docs) |
| `d95b8b0fbbc7` | `ab32b75906c9` | oui | ci: add GitHub Actions workflow (ruff, pytest, coverage >= 90%) |
| `13247e20751e` | `18d1562188d9` | oui | feat(data): download, validate and split AI4I 2020 dataset with EDA |
| `4e7677c69f7d` | `fe3c22a6ed27` | oui | feat(ml): add sklearn pipeline, model comparison and C1 training on D1 |
| `5ab02550c925` | `30d44ee3e506` | oui | feat(ml): add model evaluation, local benchmark and frozen promotion policy |
| `1d7ba1b96c60` | `6974c5f37d29` | oui | feat(api): add FastAPI backend with verified model bundle, prediction history and metrics |
| `4c9bd25316af` | `5ad1c139bd6e` | oui | feat(web): add React frontend foundation with Dashboard and System Health |
| `330c77a0cbe0` | `4b00fc9657fd` | oui | feat(web): add Prediction and Prediction History pages |
| `5751478e5f37` | `be1cb9240a5f` | oui | feat(web): add Model Performance and Model Information pages |
| `1d7f72e28e0a` | `d0a5677482de` | oui | test: add end-to-end smoke test, accessibility audit and phase 9 evidence |
| `422c9212116f` | `58a29b3342e2` | oui | feat(dvc): version data with DVC and define the training pipeline |
| `8cc393014c43` | `1bd06b01656b` | oui | chore(dvc): lock the pipeline (C1 on D1, artifact b08daf0e reproduced byte for byte) |
| `91640ecd0222` | `ce9ca0c0e313` | oui | fix(dvc): ignore data files by extension so DVC finds the .dvc pointers |
| `b6720c21a96c` | `ec667df3c326` | oui | docs(dvc): document the DVC pipeline, remote and reproducibility (phase 10) |
| `29b3eba94505` | `2f71fc0e62a0` | oui | feat(mlops): MLflow tracking, Model Registry and Continuous Training cycle |
| `43c8ad2b4fbd` | `a823057c2525` | oui | fix(ct): UTF-8 console output for the CT and tracking CLIs |
| `abc6201ca067` | `1031e0ad3485` | oui | docs(mlflow): register stable C1 as v1 champion via the CT cycle (phase 11) |
| `7ff248d5374a` | `6c8a4be0f069` | oui | docs: close phase 11 (README status, MLflow section of the DevOps handoff v0.11) |
| `fafdd4c9cf9b` | `6d36a369fa30` | oui | test: guard real artifacts during the test session |
| `a594fe334ed8` | `673aabd9575e` | oui | feat(ct): CT workflow, CT -> CD contract and documentation (phase 12) |
| `4e508d6ca828` | `edb7b351f68b` | oui | feat(monitoring): complete Prometheus metrics and registry-aware Model Card (phase 13) |
| `a87adf2eae73` | `59da3640502e` | oui | data: train on D2 = D1 + reserve (scenario A, configuration C1 unchanged) |
| `72a3d4964b7d` | `eaaa34635a76` | oui | test: check the active training set against its declared composition |
| `d44611b8d795` | `bed9a968096b` | oui | chore(dvc): lock D2 pipeline outputs of champion v2 (scenario A) |
| `c489feef21f9` | `1aa399bc9e41` | oui | feat(params): configuration C2 = C1 with max_depth 8 (scenario B, data D2 unchanged) |
| `bc6b0df71c09` | `80d533c05052` | oui | test: compare trained metadata with the params actually used |
| `358af609a3d4` | `2c4ad4888cad` | oui | chore(dvc): lock C2/D2 pipeline outputs of champion v3 (scenario B) |
| `6508e2b466e2` | `54bc6b013256` | oui | docs: scenarios A and B results (scenario C: documentation-only change) |
| `c35839b6d38f` | `186233e13614` | local | experiment: configuration C3 = decision stumps (scenario D, deliberately degraded) |
| `bbec25869da1` | `ef071b2e6d3f` | local | chore(dvc): pipeline outputs of the rejected C3 candidate (scenario D, kept for evidence) |
| `c09f29d6e22f` | `398b0e3698a4` | oui | feat(ml): one-time final evaluation on the test set after a written freeze |
| `7aa99ccea725` | `b927d14ea619` | oui | chore(ml): freeze the selection (champion v3) before the final test evaluation |
| `b668a4f18315` | `8af274d57fee` | oui | feat(ml): final evaluation of champion v3 on the independent test set |
| `621cd4d4395e` | `d8a0c8293867` | oui | docs: phase 14 scenarios, final evaluation, Model Card v3 and DevOps handoff 0.14 |
| `c42978ec0ace` | `61331909e7f2` | oui | docs: publication readiness (fresh-clone procedure, artifact retrieval, final report) |

## Identifiants complets

```text
ancien                                   actuel
48a3992a89edad0910c327b9f2f6486131b9c966 f2c8df934c62d7e41de503b8e3a42669eed49c47
d95b8b0fbbc73e0b03db4b47170d87968c48463d ab32b75906c9d7214f03029c66f28232dca183d1
13247e20751ee56ab4a5ac87e32e089ce31979f6 18d1562188d9f4f3d9d4b785dcfccbd66582bed0
4e7677c69f7d0ced05e8c6a1a586788685abc388 fe3c22a6ed2738b94559788bd05fae79e4fc6712
5ab02550c925ddd5f3d98253b1806ea348c933e5 30d44ee3e5067a2abb1cd37e7aa69c12bdb56bbf
1d7ba1b96c604e2b6272460dcae245cba09af235 6974c5f37d2913c0aed89a0d1620f4681a2cd2cb
4c9bd25316afb005d08f14bced6b775e98428627 5ad1c139bd6ed2851c18feef038aad8001bac283
330c77a0cbe02a864cbbb64c23f04404fad8263e 4b00fc9657fdad81a4c7cc54034b8a4fe6852c13
5751478e5f37c9a0d30c9bca2b142a1bdd7d4adc be1cb9240a5fbb479709674bf869ae8caf448a74
1d7f72e28e0ab4514e46665cddd155f976c7691f d0a5677482de798a97f3e440ca58c56c82152660
422c9212116fe0c519c876b630072903dec7aedd 58a29b3342e216bc262338ef872887eddf59ac33
8cc393014c434cba639ab270a50f0cd55ae959da 1bd06b01656bfd067658647afdc93ac6a2536afc
91640ecd022203bacda99217d5ff01066bbfcb74 ce9ca0c0e313b90a6c7e4e6f6c728f0e5334307f
b6720c21a96cb0c34c1750494d5426bd376fe3f3 ec667df3c326a6a2d1e484469e2a6e5cb3346850
29b3eba94505323ab5b0ab577c45337a2c3504ae 2f71fc0e62a087d49a3ca58508e8ebfd6fe9b1aa
43c8ad2b4fbd614911f00a297f1356570a5d4e23 a823057c2525da6dba740b1e3979be5e2bf01e73
abc6201ca0679c3283323afaacb73286233926db 1031e0ad34854b11c30f7d5485f7c719ba24b6a4
7ff248d5374a848edf61139f83ad135437ee2082 6c8a4be0f0697f3638b5332dca470ba2c5bad745
fafdd4c9cf9b278ef1ad80611205d5f6f8f6a69f 6d36a369fa3067a87ab0149e860b587ca60633b9
a594fe334ed85d28462efd552f9aaec5fdc07c1a 673aabd9575e288fc7c7481bedc45b90a3ba826a
4e508d6ca828c30eca14db0ce1e08652d468f8b3 edb7b351f68b85fa5200f24edb17d68e88f8bbf9
a87adf2eae73a9b94ccbd3fc20764a9fe81bfb0d 59da3640502e087deb33c9c38f764a411ca931f8
72a3d4964b7d3e965ad5f77e70238d7a850f3e44 eaaa34635a761b40d05392b2ace1c58a34698a5e
d44611b8d7955c525bd495285e65f173e63a012b bed9a968096bdc86ba694ce764e872d4f17db611
c489feef21f9a9379b6095f6d2e60fa89b718bc6 1aa399bc9e413883385da2ce12fb68eeb997d22d
bc6b0df71c099240736263923ce4b4d06ce63801 80d533c05052288aff5b0d0d867223c126bc2a76
358af609a3d4ca64fd1b5f458cd2c83d6663f807 2c4ad4888cada576617e63caf347a432ae851c24
6508e2b466e2e62c1b6a2c6d6ef64a4cea2eba6d 54bc6b013256f9a9d8c346a0f5cd9c07d72a79a2
c35839b6d38fcd3c4e6645db6fcc35b548bfdce8 186233e13614afc014e7132fcfb50b5aed50bbe3
bbec25869da17d609f5965ac42f5b98dad2397c0 ef071b2e6d3f3a351644a684013f3db11a8b3578
c09f29d6e22fb57d0bbde70b5088572076f7a1cf 398b0e3698a46f2f8705fbb82a3231e1ddbe7563
7aa99ccea725489506232301b056a9c50655733f b927d14ea61967eb7a73ea425b1573846b50aac8
b668a4f1831513e1bbbf0585b75901421a1d538c 8af274d57fee7f2156a748f1e6ab86b285a01ff0
621cd4d4395ea780fec1f0750a01e6f185c83712 d8a0c82938675b6466f451d93f36dbaefe581c3b
c42978ec0acebcca1271a4507589c8e8184d5920 61331909e7f209c193faf8e6502e3df233a604de
```
