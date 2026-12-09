# Plate tensile scenario generator V4.1 — job exchange

Open `../tensile_calculator.html` in a browser, or choose Tensile calculator from the application's home screen. All calculation and job validation logic is local; the application makes no LLM API calls. The `plate-tensile-training-qa/1.0` specimen handoff is used by Mechanical Curve Studio. The editable `plate-tensile-job/1.0` format is for opening, reviewing and saving jobs in the calculator.

## Workflows

- Resume: Save editable job, then choose that JSON on another session. Validate and explicitly Apply as editable draft. Legacy V4 training QA JSON is also accepted; inactive fields absent in the old format cannot be recovered.
- Prepare from a procedure/calculation: copy or download the LLM prompt, attach your source documents to the LLM, then paste or choose its returned JSON. Validate before applying. Missing data is represented by null; source notes and locators are retained. A source calculation is an expected value, not a solver input.
- Validate: review fixed inputs, expected vs recomputed values, conflicts, unresolved cells and reference comparisons. After editing, choose Check current job. Original imported calculated expectations remain available as historical comparison values. Editing a fixed value invalidates its original cell evidence association. Export training QA JSON/Markdown for a snapshot with the comparison table.
- Save: editable JSON stores the current fixed inputs, modes, geometry, gauge controls, material and reference data, original calculated expectations and source context. The QA export is a calculation snapshot, not the preferred editable job format.

## Contract

`plate-tensile-job/1.0`. See JSON Schema and blank template. All twelve cells are required per specimen; values may be null. `fixed` values are independent solver constraints; `calculated` values are optional source expectations. The calculator does not infer missing specimen measurements. `direct` area mode makes b and t0 inactive; `dimensions` enforces S0 = b*t0. `manual` gauge treats L0 as independent; `prop` uses reference k or explicitly uses 5.65; `fixed50`, `fixed80` and `ref` use fixed gauge lengths. Do not choose a gauge equation unless supported by the source.

The browser implements additional semantic checks beyond the JSON Schema. Comparison tolerance is 0.005 in the displayed unit plus 1 ppm of the larger magnitude, not a measurement uncertainty or acceptance criterion. Material reference limits are not independently authenticated. No reference selected is N/A, not a pass. Imported jobs and all generated values remain explicitly marked as simulated calculation reviews. Original measurement records must remain separate.

## Included example

`example_calculation_review.json`: fictional worksheet, intentionally inconsistent expected Fmax=55 kN. Independent recalculation from area 120 mm² and Rm=450 MPa gives 54 kN. No material reference or unspecified dimensions are invented. The expected difference is -1 kN.

`example_curve_handoff.json` is an illustrative specimen export from the calculator browser test (145.5 kN). It can be opened in Curve Studio as a practice transfer. It is not measured test data.

## Verification

38 browser checks in headless Chromium using document content, covering existing calculation, job round trip, legacy QA, source expectation preservation, schema checks, invalid inputs, QA exports, custom references and Curve Studio handoff. Browser loading via file:// was restricted by the test environment; content was tested directly. Native Windows browser file opening and real-user testing have not been performed. Existing material tables and equation assumptions have not been independently revalidated.
