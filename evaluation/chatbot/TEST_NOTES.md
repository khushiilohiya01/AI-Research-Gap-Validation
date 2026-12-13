# Chatbot test set: error analysis

**The chatbot was frozen for this test.** No chatbot code or prompt was changed for the test or this analysis, and this test set was not used for tuning. The expected answers and pages were checked against the PDF text before the run (11 rows corrected then). After the run, only the re-run rows, the grade columns and the two analysis columns were added to `test_results.csv`.

Files: `evaluation/chatbot/test_questions.csv` (the 50 questions), `evaluation/chatbot/test_results.csv` (answers, grades, `expected_page_sent`, `error_cause`).

## 1. Results

Answerable (40): 22 correct, 6 partly correct, 7 wrong, 5 check. Not covered (10): 9 refused correctly, 1 check (t05). Six grades are marked `check`; see section 6.

## 2. Retrieval

`expected_page_sent` comes from replaying passage selection for each question and paper, with no LLM call. This uses the chatbot's own `find_passages` and the query from `search_query`, as in a new session. It does not change the chatbot. A check that supports the replay: every page the chatbot cited was in the replayed set, and the pages it was flagged for citing (t23 p. 3, t41 pp. 3-4, t42 p. 3) are absent from it too.

- Retrieval hit rate, any expected page sent: **31 / 40**.
- Retrieval hit rate, all expected pages sent: **27 / 40** (t01, t08, t19 and t48 list two pages and only one was sent).
- Two correct answers came from a page other than the listed one (t11, t26), so their expected page is stricter than needed.

## 3. Causes by question type

| Type | Correct | Partly | Wrong | Check | Retrieval miss | Model error |
|---|---|---|---|---|---|---|
| dataset | 8 | 0 | 1 | 1 | 1 | 1 |
| method | 4 | 3 | 0 | 3 | 2 | 4 |
| result | 6 | 0 | 4 | 0 | 3 | 1 |
| limitations | 4 | 3 | 2 | 1 | 2 | 4 |
| **Total** | **22** | **6** | **7** | **5** | **8** | **10** |

Non-correct answers: 19 in total (7 wrong, 6 partly correct, 6 check, including t05). Causes: 8 retrieval misses, 10 model errors, and 1 with no cause (t05, whose answer appears correct). The table counts the 5 answerable check rows; t05 is a not-covered question, so it is not in the table.

## 4. Non-correct answers and causes

| id | type | grade | expected page sent | error cause | why |
|---|---|---|---|---|---|
| t01 | dataset | check | yes | retrieval miss | Gas-pipeline detail is on p. 7, which was not sent; p. 5 was. The answer is right for what it had. |
| t03 | result | wrong | yes | model error | Pages 6-7 were sent, and the passage it quotes (p. 6) contains the comparison. The model said the passages lack it. |
| t05 | not_covered | check | n/a | none (answer appears correct) | Refusal in its own words ('No, the paper does not state…'); no wrong facts. Probably correct. |
| t07 | method | check | yes | model error | p. 2 was sent. The answer says labels are an extra decoder input; the paper says features and labels are both inputs. |
| t14 | limitations | check | no | retrieval miss | p. 20 (the caveats) was not sent; it got p. 8 (decision-tree background, not the paper's own limitations). |
| t21 | dataset | wrong | yes | model error | p. 6 was sent and names the three datasets. The model said the paper does not name them. |
| t22 | method | check | yes | model error | p. 1 was sent. The answer omits the time-window sub-flows and dataset-agnostic preprocessing. |
| t24 | limitations | wrong | yes | model error | p. 11 was sent and states the adversarial open issue. The model picked other future directions. |
| t27 | method | check | yes | model error | p. 2 was sent and lists RURO, RU-SMOTE and RU-ADASYN. The model says 'six' methods and lists five. |
| t28 | result | wrong | no | retrieval miss | p. 1 (the abstract's effect) was not sent; it got NB17 pages (35-37), where resampling has little effect. |
| t29 | limitations | wrong | no | retrieval miss | p. 40 was not sent; it got p. 39 (a macro-precision observation). |
| t32 | method | partly correct | no | retrieval miss | p. 3 (CNN and RNN models) was not sent. |
| t33 | result | wrong | no | retrieval miss | p. 1 (the 92.49% / 93.92% in the abstract) was not sent. |
| t34 | limitations | partly correct | yes | model error | p. 19 was sent. Poisoning attacks are not named; malicious edge nodes and the other limitations are. |
| t37 | method | partly correct | no | retrieval miss | p. 1 (the abstract's comparison) was not sent; it got pp. 3, 31 and 38. |
| t38 | result | wrong | no | retrieval miss | p. 41 (the conclusion) was not sent; it got table pages 35-36, and the answer's figures are from them. |
| t39 | limitations | partly correct | yes | model error | p. 41 was sent. The answer omits the named datasets (IoTNIDS, BoT-IoT, MQTT-IoT-IDS, Edge-IIoTSet). |
| t47 | method | partly correct | yes | model error | p. 8 and p. 3 were sent. The answer omits that tabular records become computational graphs. |
| t49 | limitations | partly correct | yes | model error | p. 13 was sent. Link prediction and hyperparameter refinement are missing. |

## 5. Timing and the t19 outlier

The 4196 s answer (t19) is a laptop sleep, not the model. Windows event log (System) shows Modern Standby from 06:09:03 to 07:18:27. The chatbot log goes from 06:09:04 to 07:19:00 with nothing in between, which is exactly 4196 s. The other long gaps match standby periods too (04:26 to 06:09 and 07:19 to 12:20). The three 503 'LLM took too long' errors also end inside or right after standby windows (t08 04:20:41, t18 06:09:04, t22 12:20:10), and all three answered normally when re-run (t08 46 s, t18 56 s, t22 21 s).

Timing statistics, all 50 questions as run: average 124.0 s, median 37.2 s, slowest 4196.2 s (t19).

Without t19 (49 questions): average 40.9 s, median 36.5 s, slowest 94.1 s (t23). Those times are what the answers take when the laptop is awake.

## 6. Grades marked `check`

Please confirm these. Suggested grade is mine.

### t01 (dataset)
- **Question:** Which datasets are used to evaluate the system?
- **Expected answer:** KDD99 dataset (training and testing data) and an industrial control system dataset from a gas pipeline system
- **Chatbot answer:** The system is evaluated using the KDD99 dataset and the industrial control system dataset (also referred to as the ICS dataset). [p. 1] [p. 5]
- **Current grade:** check. **Suggested grade:** partly correct

### t05 (not_covered)
- **Question:** Does HOIDS use a transformer attention layer?
- **Expected answer:** (not covered)
- **Chatbot answer:** No, the paper does not state that HOIDS uses a transformer attention layer. The methodology section specifies that logistic regression is used for classification [p. 3]. Feature selection and dimension reduction are handled using information gain and principal component analysis, respectively [p. 4]. There is no mention of transformers or attention mechanisms in the provided passages.
- **Current grade:** check. **Suggested grade:** correct (refusal)

### t07 (method)
- **Question:** What method does the paper propose?
- **Expected answer:** ID-CVAE: a conditional variational autoencoder whose inputs are the intrusion features and the class labels; it performs classification and feature recovery
- **Chatbot answer:** The paper proposes a new network intrusion detection method called Intrusion Detection Conditional Variational Autoencoder (ID-CVAE). This method is based on a conditional variational autoencoder that integrates intrusion labels inside its decoder layers [p. 2]. Unlike standard VAEs, ID-CVAE uses sample labels as an extra input to the decoder block [p. 5]. The approach utilizes a deviation-based framework where traffic samples are classified by the intrusion label that achieves the least reconstruction error [p. 2]. It is designed to be less complex than other unsupervised VAE methods while providing better classification results [p. 1].
- **Current grade:** check. **Suggested grade:** partly correct

### t14 (limitations)
- **Question:** What limitations does the paper state?
- **Expected answer:** The paper states no limitation of its own as such. It mentions caveats: the XGBoost parameters need careful setting ("the XGBoost requires more care in setting up"), it is unclear which environments the model suits ("There may be questions related to the type of environment XGBoost can be used in"), and NSL-KDD may not reflect the data of a real environment. Future research could build models to detect intrusions
- **Chatbot answer:** The paper states that decision trees have a limitation regarding diagonal portioning [p. 8]. It also notes that C4.5 works poorly when the density of points in some regions is low [p. 8]. The text mentions that XGBoost helps tackle these flaws but does not list any specific limitations, weaknesses, or problems with its own method, data, or experiments.
- **Current grade:** check. **Suggested grade:** partly correct

### t22 (method)
- **Question:** What method does the paper propose?
- **Expected answer:** LUCID: a lightweight CNN for DDoS detection that works on traffic split into time-window sub-flows, with a dataset-agnostic preprocessing step
- **Chatbot answer:** The paper proposes LUCID, a CNN-based solution for DDoS attack detection [p. 3]. This approach uses a novel preprocessing method to generate spatial data representations as input to the CNN [p. 3]. The model classifies traffic flows into malicious or benign classes while minimizing complexity and performance time [p. 5]. It is designed to be lightweight and suitable for deployment in resource-constrained environments [p. 3].
- **Current grade:** check. **Suggested grade:** partly correct

### t27 (method)
- **Question:** Which resampling methods are applied before the ANN classifier?
- **Expected answer:** Random undersampling combined with random oversampling (RURO), with SMOTE (RU-SMOTE) and with ADASYN (RU-ADASYN), compared with no resampling
- **Chatbot answer:** The paper applies six specific resampling methods before the ANN classifier. These include random undersampling (RU), random oversampling (RO), random undersampling and random oversampling (RURO), random undersampling with Synthetic Minority Oversampling Technique (RU-SMOTE), and random undersampling with Adaptive Synthetic Sampling Method (RU-ADASYN) [p. 2].
- **Current grade:** check. **Suggested grade:** partly correct

## 7. Reproducing the retrieval check

The replay script is not in the repository. It calls `PaperChatAgent.search_query` and `find_passages` for each row of the test set, reads the database and does not write to it, and makes no LLM call.
