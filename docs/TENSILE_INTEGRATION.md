# Tensile calculator integration — Mechanical Curve Studio 3.4.2-rc1 / Calculator 4.1

## Purpose
Use the offline calculator to review specimen calculations and prepare explicitly hypothetical scenarios. The curve studio either reconstructs an existing scan or creates an explicitly illustrative curve from a digitized template. Neither application establishes material conformity or issues test certificates.

## Editable jobs
Open the Job workspace in the calculator. Save editable jobs, import canonical JSON prepared by an LLM from procedures/calculations, or reopen legacy QA snapshots. Validate the structure, review independently recalculated results, and apply as an editable draft. Fixed cells represent independent inputs; calculated cells represent optional expected results. Missing inputs remain null. The calculator retains source expectations and flags discrepancies; compare with the source and applicable standards before drawing engineering conclusions. See `../tools/job_exchange/README.md` and the schema, prompt and examples alongside it.

## Curve transfer
Choose a specimen and export to Curve Studio using the calculator's `plate-tensile-training-qa/1.0` schema. Return to the terminal, import the JSON, select the specimen and explicitly start the illustrative job. The importer verifies the specimen's diagnostic errors, units, Fmax (kN), Rm (MPa), S0 (mm²) and algebraic consistency. A calculation-only job may still require review of its expected-versus-computed differences before transfer. Only maximum load is transferred. Peak and fracture-onset displacement remain independent inputs; the tool does not equate permanent gauge elongation or A with machine displacement. The export metadata records specimen ID, source hash, imported force and actual model peak. The illustrative provenance remains in chart and data exports.

## Runtime and verification
The calculator runs in the default browser; no server or API key is required. The TUI and calculator exchange local JSON files. Browser checks and source/runtime self-tests are recorded in the release. The built-in material limits have not been independently validated. Native Windows build and clean-machine operation, actual user testing and material conformity remain outside the completed verification.
