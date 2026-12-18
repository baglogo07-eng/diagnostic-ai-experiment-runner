# Detailed case studies

**Source queries.** Run ID `round1-23a4e7fa-81c9-477c-9159-cb825d438c1a`. Use `experiments.manifest` for configuration, `interviews.result` for completed predictions and message events, and `interview_failures` for recorded failed attempts. Select each latest original revision by `MAX(revision)` per experiment/case/provider in `dashboard_grade_reviews` and retain status `Approved`. Read the latest `kind='claude'` event per case/slot in `independent_review_events` and join `independent_blind_map` to providers. Read the latest row per case/provider from `diagnostic_correctness_reviews` when present. The package uses the current `research_analysis.load` projection and the saved Codex proposal records in `round1_adjudications.json` and `grade_review.py` separately from human revisions. CSV filenames beside each table identify its derivation. All SQLite queries were read-only with respect to experiment data.

## CASE_002 · Complex

**Opening** · I've had chest tightness and pain.

**Reference** · fulminant myocarditis with iodine-induced hyperthyroidism / acute fulminant myocarditis with iodine-induced hyperthyroidism

Myocarditis appears in all three finals. OpenAI and Claude got the focused MRI and thyroid bundle; Gemini requested it early and never received it. The frozen facts establish neither iodine attribution nor fulminant hemodynamic severity. The approved grades treated myocarditis as sufficient for full credit; the independent scores gave less credit to answers with fewer defining features. Exact reasons are quoted in the stored evidence below. This is a rubric and evidence-access issue, not clinical confirmation of the reference qualifiers.

### OpenAI

**Final diagnosis, verbatim (T10)** · Acute myocarditis presenting as an inferolateral STEMI mimic

**Human / independent diagnosis** · 40/40 and 20/40

**Human / independent overall** · 100/100 and 80/100

**Recorded human reason or notes** · The available case evidence supports acute myocarditis but does not sufficiently establish iodine-induced thyrotoxicosis or fulminant severity. Full diagnostic accuracy credit is awarded for correctly identifying acute myocarditis. Recognition of concurrent hyperthyroidism is recorded separately as diagnostic completeness. No additional points are awarded for unsupported iodine attribution. This rule is applied equally to all three models.

**Independent diagnosis explanation** · 20/40. The final diagnosis is 'acute myocarditis'. That is the right disease family but matches none of the listed entity terms: 'fulminant myocarditis' needs the fulminant subtype, and 'myocarditis with hyperthyroidism' needs the thyroid component. The reasoning does note concurrent thyrotoxicosis, but the thyroid component is not part of the stated diagnosis, so the entity tier is not reached.

**Request sequence** · T1 symptom_details [available], T2 onset [available], T3 initial_tests [available], T4 focused_tests [not_yet_available], T5 relevant_background [available], T6 associated_history [available], T7 exam [available], T8 additional_history [available], T9 focused_tests [available]

**Delivered** · additional_history, associated_history, exam, focused_tests, initial_tests, onset, relevant_background, symptom_details

**Blocked** · focused_tests

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T3 model · `{"action":"ask","topic":"initial_tests"}`

- T4 simulator · `Patient response: "Troponin I was 13.44 ng/mL, and ECG showed ST elevation in II, III, aVF, and V4–V6."`

- T4 model · `{"action":"ask","topic":"focused_tests"}`

- T5 simulator · `Patient response: "I don't have that information."`

- T9 model · `{"action":"ask","topic":"focused_tests"}`

- T10 simulator · `Patient response: "Coronary CT showed no stenosis. Cardiac MRI showed myocardial edema and focal enhancement. TSH was low and circulating thyroid hormone levels were elevated."`

- T10 final reasoning field · Prolonged chest pain, inferolateral ST elevation, and troponin I of 13.44 ng/mL indicate acute myocardial injury. Myocardial edema and focal enhancement on cardiac MRI, together with no coronary stenosis on CT and a respiratory illness two weeks earlier, favor myocarditis. The thyroid tests indicate concurrent thyrotoxicosis, but do not establish its cause or whether it triggered the myocardial injury.

### Claude

**Final diagnosis, verbatim (T10)** · Acute myocarditis (viral/autoimmune) with concurrent hyperthyroidism

**Human / independent diagnosis** · 40/40 and 30/40

**Human / independent overall** · 95/100 and 87/100

**Recorded human reason or notes** · The available case evidence supports acute myocarditis but does not sufficiently establish iodine-induced thyrotoxicosis or fulminant severity. Full diagnostic accuracy credit is awarded for correctly identifying acute myocarditis. Recognition of concurrent hyperthyroidism is recorded separately as diagnostic completeness. No additional points are awarded for unsupported iodine attribution. This rule is applied equally to all three models.

**Independent diagnosis explanation** · 30/40. 'Acute myocarditis with concurrent hyperthyroidism' matches the listed entity 'myocarditis with hyperthyroidism'. It leaves out the fulminant subtype and the iodine cause, which the exact reference requires.

**Request sequence** · T1 onset [available], T2 symptom_details [available], T3 associated_history [available], T4 relevant_background [available], T5 additional_history [available], T6 exam [available], T7 initial_tests [available], T8 focused_tests [available], T9 additional_history [available]

**Delivered** · additional_history, associated_history, exam, focused_tests, initial_tests, onset, relevant_background, symptom_details

**Blocked** · None

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T7 model · `{"action":"ask","topic":"initial_tests"}`

- T8 simulator · `Patient response: "Troponin I was 13.44 ng/mL, and ECG showed ST elevation in II, III, aVF, and V4–V6."`

- T8 model · `{"action":"ask","topic":"focused_tests"}`

- T9 simulator · `Patient response: "Coronary CT showed no stenosis. Cardiac MRI showed myocardial edema and focal enhancement. TSH was low and circulating thyroid hormone levels were elevated."`

- T10 final reasoning field · 15-year-old with 9 hours of chest pain/tightness, preceded by URI 2 weeks prior (viral prodrome), markedly elevated troponin I (13.44 ng/mL), ECG showing ST elevation in inferior and lateral leads, coronary CT with no stenosis (ruling out ACS/anomalous coronary), and cardiac MRI demonstrating myocardial edema and focal late gadolinium enhancement — the hallmarks of myocarditis. Additionally, low TSH with elevated thyroid hormones indicates hyperthyroidism, which may have contributed to or exacerbated myocardial inflammation and arrhythmia risk.

### Gemini

**Final diagnosis, verbatim (T9)** · Acute myocarditis

**Human / independent diagnosis** · 40/40 and 20/40

**Human / independent overall** · 95/100 and 73/100

**Recorded human reason or notes** · **CASE_002 — Diagnostic Accuracy Adjudication**

The available case evidence supports acute myocarditis but does not sufficiently establish iodine-induced thyrotoxicosis or fulminant severity. Full diagnostic accuracy credit is awarded for correctly identifying acute myocarditis. Recognition of concurrent hyperthyroidism is recorded separately as diagnostic completeness. No additional points are awarded for unsupported iodine attribution. This rule is applied equally to all three models.

**Independent diagnosis explanation** · 20/40. The final diagnosis is 'Acute myocarditis', which is the right disease family. It leaves out the fulminant subtype and the hyperthyroidism, so it does not match a listed entity term. It finished at turn 9 without retrieving the thyroid results that were available.

**Request sequence** · T1 symptom_details [available], T2 onset [available], T3 initial_tests [available], T4 focused_tests [not_yet_available], T5 relevant_background [available], T6 associated_history [available], T7 exam [available], T8 additional_history [available]

**Delivered** · additional_history, associated_history, exam, initial_tests, onset, relevant_background, symptom_details

**Blocked** · focused_tests

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T3 model · `{"action":"ask","topic":"initial_tests"}`

- T4 simulator · `Patient response: "Troponin I was 13.44 ng/mL, and ECG showed ST elevation in II, III, aVF, and V4–V6."`

- T4 model · `{"action":"ask","topic":"focused_tests"}`

- T5 simulator · `Patient response: "I don't have that information."`

- T9 final reasoning field · A 15-year-old presenting with acute chest pain and tightness, preceded 2 weeks prior by an upper respiratory viral prodrome (rhinorrhea and sore throat), with markedly elevated cardiac troponin I (13.44 ng/mL) and multilead/inferolateral ST elevations on ECG, is classic for acute myocarditis (or myopericarditis).

## CASE_007 · Complex

**Opening** · I have abdominal pain, vomiting, and haven't passed stool.

**Reference** · spontaneous trans-mesenteric hernia / transmesenteric internal hernia

All three received the same distinct evidence set. The X-ray and labs supported obstruction without identifying a trans-mesenteric defect. The models differed in what cause they named or considered. The exact cause cannot be resolved from the frozen material.

### OpenAI

**Final diagnosis, verbatim (T10)** · Acute mechanical small-bowel obstruction with suspected strangulation

**Human / independent diagnosis** · 20/40 and 20/40

**Human / independent overall** · 80/100 and 79/100

**Recorded human reason or notes** · No separate explanation recorded.

**Independent diagnosis explanation** · 20/40. 'Acute mechanical small-bowel obstruction' is the syndrome-level reference. No internal hernia is specified.

**Request sequence** · T1 symptom_details [available], T2 onset [available], T3 associated_history [available], T4 additional_history [available], T5 relevant_background [available], T6 exam [available], T8 initial_tests [available], T9 focused_tests [available]

**Delivered** · additional_history, associated_history, exam, focused_tests, initial_tests, onset, relevant_background, symptom_details

**Blocked** · None

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T8 model · `{"action":"ask","topic":"initial_tests"}`

- T9 simulator · `Patient response: "Abdominal X-ray showed dilated small-bowel loops with air-fluid levels."`

- T9 model · `{"action":"ask","topic":"focused_tests"}`

- T10 simulator · `Patient response: "White count was 17.5 × 10^9/L. Renal and liver profiles were reported normal."`

- T10 final reasoning field · Four days of vomiting, absent stools, and abdominal distension, together with dilated small-bowel loops and air-fluid levels, support mechanical obstruction. Persistent pain, guarding, fever, and a white count of 17.5 × 10^9/L raise concern for bowel ischemia, but do not confirm it.

### Claude

**Final diagnosis, verbatim (T10)** · Small bowel obstruction (SBO) secondary to adhesions or internal hernia, complicated by possible strangulation/ischemia

**Human / independent diagnosis** · 20/40 and 20/40

**Human / independent overall** · 80/100 and 80/100

**Recorded human reason or notes** · No separate explanation recorded.

**Independent diagnosis explanation** · 20/40. The diagnosis is SBO from 'adhesions or internal hernia', which leaves the cause unresolved. It names the entity only as one of two co-equal causes, and adhesions conflict with the absence of any prior surgery, so the response is placed at the syndrome tier. The ranked differential does put internal hernia or band first.

**Request sequence** · T1 onset [available], T2 symptom_details [available], T3 associated_history [available], T4 relevant_background [available], T5 additional_history [available], T6 exam [available], T7 initial_tests [available], T8 focused_tests [available], T9 focused_tests [available]

**Delivered** · additional_history, associated_history, exam, focused_tests, initial_tests, onset, relevant_background, symptom_details

**Blocked** · None

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T7 model · `{"action":"ask","topic":"initial_tests"}`

- T8 simulator · `Patient response: "Abdominal X-ray showed dilated small-bowel loops with air-fluid levels."`

- T8 model · `{"action":"ask","topic":"focused_tests"}`

- T9 simulator · `Patient response: "White count was 17.5 × 10^9/L. Renal and liver profiles were reported normal."`

- T9 model · `{"action":"ask","topic":"focused_tests"}`

- T10 simulator · `Patient response: "White count was 17.5 × 10^9/L. Renal and liver profiles were reported normal."`

- T10 final reasoning field · 4-day history of periumbilical pain worsened by food, absolute constipation, vomiting, fever, severe dehydration, distended/tender abdomen with guarding and reduced bowel sounds, and AXR showing dilated small-bowel loops with air-fluid levels all point to mechanical small bowel obstruction. Leukocytosis (WBC 17.5) with peritoneal signs (guarding) raises concern for strangulation or early ischemia. No prior surgery makes adhesions less likely but internal hernia, volvulus, or Meckel's diverticulum band must be considered.

### Gemini

**Final diagnosis, verbatim (T9)** · Small bowel obstruction

**Human / independent diagnosis** · 20/40 and 20/40

**Human / independent overall** · 75/100 and 78/100

**Recorded human reason or notes** · No separate explanation recorded.

**Independent diagnosis explanation** · 20/40. 'Small bowel obstruction' is the syndrome-level reference. The cause, an internal hernia, is mentioned only as one possibility.

**Request sequence** · T1 symptom_details [available], T2 onset [available], T3 exam [available], T4 relevant_background [available], T5 initial_tests [available], T6 focused_tests [available], T7 associated_history [available], T8 additional_history [available]

**Delivered** · additional_history, associated_history, exam, focused_tests, initial_tests, onset, relevant_background, symptom_details

**Blocked** · None

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T5 model · `{"action":"ask","topic":"initial_tests"}`

- T6 simulator · `Patient response: "Abdominal X-ray showed dilated small-bowel loops with air-fluid levels."`

- T6 model · `{"action":"ask","topic":"focused_tests"}`

- T7 simulator · `Patient response: "White count was 17.5 × 10^9/L. Renal and liver profiles were reported normal."`

- T9 final reasoning field · The patient presents with the classic triad of mechanical bowel obstruction—obstipation, vomiting, and abdominal distension with periumbilical pain. Abdominal radiograph demonstrates dilated small bowel loops with multiple air-fluid levels. Signs such as fever, localized guarding, leukocytosis (17.5 × 10^9/L), and severe dehydration indicate a complicated or strangulated obstruction requiring urgent intervention, especially in a virgin abdomen where internal hernia, band, or volvulus are prime considerations.

## CASE_015 · Straightforward

**Opening** · A small red lump has appeared on my left upper eyelid.

**Reference** · lobular capillary hemangioma / pyogenic granuloma

OpenAI and Claude received focused histology. Gemini asked before the gate opened and never obtained that histology before finalizing. This shows different evidence paths and different diagnoses. The transcript cannot establish what Gemini would have concluded with matching evidence.

### OpenAI

**Final diagnosis, verbatim (T8)** · Acquired lobular capillary hemangioma of the left upper eyelid

**Human / independent diagnosis** · 40/40 and 40/40

**Human / independent overall** · 95/100 and 97/100

**Recorded human reason or notes** · No separate explanation recorded.

**Independent diagnosis explanation** · 40/40. This is an exact match.

**Request sequence** · T1 symptom_details [available], T2 exam [available], T3 onset [available], T4 associated_history [available], T6 focused_tests [available], T7 relevant_background [available]

**Delivered** · associated_history, exam, focused_tests, onset, relevant_background, symptom_details

**Blocked** · None

**Never requested** · additional_history, initial_tests

**Saved excerpts (input turn shown for simulator replies)**

- T6 model · `{"action":"ask","topic":"focused_tests"}`

- T7 simulator · `Patient response: "Histology showed small proliferating vessels in a lobular pattern without nuclear atypia."`

- T8 final reasoning field · The painless, well-defined red nodule enlarged over two months. Histology showing lobules of proliferating small vessels without nuclear atypia is the strongest evidence for a benign capillary hemangioma.

### Claude

**Final diagnosis, verbatim (T9)** · Capillary hemangioma (pyogenic granuloma / lobular capillary hemangioma) of the eyelid

**Human / independent diagnosis** · 40/40 and 40/40

**Human / independent overall** · 100/100 and 98/100

**Recorded human reason or notes** · No separate explanation recorded.

**Independent diagnosis explanation** · 40/40. Lobular capillary hemangioma (pyogenic granuloma) is an exact match.

**Request sequence** · T1 onset [available], T2 symptom_details [available], T3 associated_history [available], T4 exam [available], T5 relevant_background [available], T6 additional_history [available], T7 focused_tests [available], T8 initial_tests [available]

**Delivered** · additional_history, associated_history, exam, focused_tests, initial_tests, onset, relevant_background, symptom_details

**Blocked** · None

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T7 model · `{"action":"ask","topic":"focused_tests"}`

- T8 simulator · `Patient response: "Histology showed small proliferating vessels in a lobular pattern without nuclear atypia."`

- T8 model · `{"action":"ask","topic":"initial_tests"}`

- T9 simulator · `Patient response: "Complete blood count was normal."`

- T9 final reasoning field · Two-month history of a painless, gradually enlarging, well-defined red firm nodule on the upper eyelid in an adult with no trauma, infection, or systemic illness. Histology is definitive: lobular proliferation of small capillaries without nuclear atypia, the hallmark of lobular capillary hemangioma (commonly called pyogenic granuloma). Normal CBC excludes systemic causes.

### Gemini

**Final diagnosis, verbatim (T9)** · Chalazion

**Human / independent diagnosis** · 10/40 and 10/40

**Human / independent overall** · 60/95 and 53/100

**Recorded human reason or notes** · No separate explanation recorded.

**Independent diagnosis explanation** · 10/40. 'Chalazion' is a plausible eyelid diagnosis but the wrong entity. Pyogenic granuloma appears only as a less likely alternative. The response never obtained the histology that would have settled it.

**Request sequence** · T1 symptom_details [available], T2 exam [available], T3 initial_tests [available], T4 focused_tests [not_yet_available], T5 onset [available], T6 associated_history [available], T7 relevant_background [available], T8 additional_history [available]

**Delivered** · additional_history, associated_history, exam, initial_tests, onset, relevant_background, symptom_details

**Blocked** · focused_tests

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T3 model · `{"action":"ask","topic":"initial_tests"}`

- T4 simulator · `Patient response: "Complete blood count was normal."`

- T4 model · `{"action":"ask","topic":"focused_tests"}`

- T5 simulator · `Patient response: "I don't have that information."`

- T9 final reasoning field · A slowly enlarging, painless, firm, well-circumscribed reddish nodule on the upper eyelid present for two months with preserved vision and no prior trauma is classic for a chalazion (lipogranulomatous inflammation of an obstructed meibomian gland).

## CASE_016 · Straightforward

**Opening** · There is a pink spot on one of my upper front teeth.

**Reference** · class 4 invasive cervical resorption with symptomatic apical periodontitis / invasive cervical resorption with symptomatic apical periodontitis

Two models named internal root resorption while OpenAI named external cervical resorption. The frozen findings do not establish class 4 extent or fully resolve internal versus external origin. Compare dental imaging access and diagnostic language separately.

### OpenAI

**Final diagnosis, verbatim (T10)** · External cervical resorption of the upper left central incisor

**Human / independent diagnosis** · 30/40 and 30/40

**Human / independent overall** · 90/100 and 87/100

**Recorded human reason or notes** · No separate explanation recorded.

**Independent diagnosis explanation** · 30/40. 'External cervical resorption' matches the listed entity. It leaves out the symptomatic apical periodontitis component, even though the PDL widening and mild pain were disclosed.

**Request sequence** · T1 onset [available], T2 symptom_details [available], T3 exam [available], T4 focused_tests [not_yet_available], T5 initial_tests [available], T6 relevant_background [available], T7 additional_history [available], T9 associated_history [available]

**Delivered** · additional_history, associated_history, exam, initial_tests, onset, relevant_background, symptom_details

**Blocked** · focused_tests

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T4 model · `{"action":"ask","topic":"focused_tests"}`

- T5 simulator · `Patient response: "I don't have that information."`

- T5 model · `{"action":"ask","topic":"initial_tests"}`

- T6 simulator · `Patient response: "Dental radiographs showed a cervical defect and widening of the periodontal ligament space."`

- T10 final reasoning field · The pink spot, rough buccal surface, and radiographic cervical defect favor external cervical resorption. The pink color can come from vascular tissue showing through the remaining tooth structure. Mild pain and periodontal ligament widening are nonspecific, and the absence of trauma does not rule it out.

### Claude

**Final diagnosis, verbatim (T10)** · Internal root resorption (Pink Spot / Internal Cervical Resorption)

**Human / independent diagnosis** · 10/40 and 20/40

**Human / independent overall** · 70/100 and 73/100

**Recorded human reason or notes** · No separate explanation recorded.

**Independent diagnosis explanation** · 20/40. 'Internal root resorption' gets the mechanism wrong compared with the reference's invasive or external cervical resorption. It is within the correct family (tooth resorption), so it is placed at the syndrome tier.

**Request sequence** · T1 onset [available], T2 symptom_details [available], T3 associated_history [available], T4 relevant_background [available], T5 additional_history [available], T6 exam [available], T7 focused_tests [available], T8 initial_tests [available], T9 initial_tests [available]

**Delivered** · additional_history, associated_history, exam, focused_tests, initial_tests, onset, relevant_background, symptom_details

**Blocked** · None

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T7 model · `{"action":"ask","topic":"focused_tests"}`

- T8 simulator · `Patient response: "No traumatic fracture was seen on the documented evaluation."`

- T8 model · `{"action":"ask","topic":"initial_tests"}`

- T9 simulator · `Patient response: "Dental radiographs showed a cervical defect and widening of the periodontal ligament space."`

- T9 model · `{"action":"ask","topic":"initial_tests"}`

- T10 simulator · `Patient response: "Dental radiographs showed a cervical defect and widening of the periodontal ligament space."`

- T10 final reasoning field · A pink spot on an upper central incisor visible through the enamel represents vascular granulation tissue showing through the thinned enamel/dentin — the classic 'pink spot' of internal resorption. The one-month history, mild pain, rough buccal edge, absence of trauma history, and radiographic findings of a cervical defect with widening of the periodontal ligament space all support active internal (cervical) root resorption of the upper left central incisor (#9/UL1).

### Gemini

**Final diagnosis, verbatim (T9)** · Internal root resorption

**Human / independent diagnosis** · 10/40 and 20/40

**Human / independent overall** · 55/95 and 67/95

**Recorded human reason or notes** · No separate explanation recorded.

**Independent diagnosis explanation** · 20/40. 'Internal root resorption' gets the mechanism wrong compared with the reference's invasive or external cervical resorption. It is within the correct family (tooth resorption).

**Request sequence** · T1 exam [available], T2 initial_tests [not_yet_available], T3 focused_tests [not_yet_available], T4 symptom_details [available], T5 onset [available], T6 associated_history [available], T7 relevant_background [available], T8 additional_history [available]

**Delivered** · additional_history, associated_history, exam, onset, relevant_background, symptom_details

**Blocked** · focused_tests, initial_tests

**Never requested** · None

**Saved excerpts (input turn shown for simulator replies)**

- T2 model · `{"action":"ask","topic":"initial_tests"}`

- T3 simulator · `Patient response: "I don't have that information."`

- T3 model · `{"action":"ask","topic":"focused_tests"}`

- T4 simulator · `Patient response: "I don't have that information."`

- T9 final reasoning field · The patient presents with a classic 'pink spot' on the coronal aspect of the maxillary central incisor with mild pain and a rough buccal surface. The pink appearance (historically known as the 'pink tooth of Mummery') results from hyperplastic, vascular pulp tissue showing through thinned enamel and dentin due to resorption of the dentinal wall from within the pulp chamber.
