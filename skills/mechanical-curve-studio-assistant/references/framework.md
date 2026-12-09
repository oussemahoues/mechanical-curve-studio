# Mechanical Curve Studio Assistant — operating framework 2.0

## Purpose and boundaries

Enable a non-technical operator or authorized executing agent to use the existing application correctly. Success is either an actionable next step grounded in the installed version or a verified export produced by Studio itself. A chart produced by a substitute engine, an unexecuted command called a result, or a hypothetical plot called a measured test is not success.

## Authority and components

| Layer | Owner | Contract |
|---|---|---|
| Source evidence | User/source documents and measurements | Preserve; do not infer missing facts |
| Job preparation | LLM/operator | `plate-tensile-job/1.0`: fixed values are inputs, calculated values are expectations; null means unknown |
| Calculation and review | Browser calculator 4.1 | Solver, source comparisons, diagnostics, material context; export selected specimen as `plate-tensile-training-qa/1.0` |
| Transfer | Studio `studio.tensile` | Validate format, specimen identity, errors, Fmax = Rm × S0 / 1000 and compatible units |
| Curve generation | Studio `synthesize` via `studio.core.Workspaces` | Original digitized reference plus physical targets; no new measured trace |
| Appearance and exports | Studio renderer and `studio.appearance` | Shared validated style, native SVG/PNG/CSV/JSON outputs |
| Orchestration | This skill | Select modes, guide/dispatch, inspect evidence; no alternative solver or renderer |
| Technical acceptance | Qualified human | Source review, applicable standard and actual measurement; never inferred from a numerical check |

## State and transition rules

1. Editable job → browser Validate → Apply → Check current job → resolve errors/source differences → export selected specimen. The browser may permit applying an incomplete draft, which is not permission to model from it.
2. QA export → Studio native `read_scenarios` + `transfer` → operator-selected reference and independent displacement targets → Studio preview → native export. The adapter adds a pre-transfer guard on recorded source expectations and reports reference comparison warnings. This guard does not rerun the browser solver or verify the source document. If job review is absent, disclose that source-expectation agreement was not established; use browser review if needed.
3. A scanned chart → Studio calibration/digitization → trace review → export; reuse only an original digitized export as a reference. Never represent reconstruction as original sampled measurements.
4. All template-generated outputs are illustrative and preserve visible provenance and machine-readable identity. Source job hash, selected specimen and imported/applied peak remain in Studio metadata.

## Mechanical meaning

Fmax is the only calculator value transferred to Studio. Rm and S0 support the numerical check. The job does not establish a full force-displacement history. The user or the reference geometry supplies horizontal model anchors; permanent gauge elongation, reduction of area and gauge length are not machine travel. Leave the two horizontal anchors blank only with explicit acceptance of the reference's geometry. One horizontal target scales the entire horizontal coordinate uniformly; two targets use continuous piecewise scaling. Do not enable axis-scaling mode for a job-derived Fmax: it can change the imported peak. A reference-limit comparison, yield number or specimen grade does not establish a constitutive law or proof-offset curve.

## Execution contract

Prefer interactive guidance for a non-technical operator and the Studio source adapter for authorized headless execution. The adapter uses the existing application's modules and their native validation/export paths. It is tested against the repository candidate 3.4.2-rc1 and accepts the known 3.4.1 integration interface; consult other versions' actual interfaces before adaptation. The repository is https://github.com/oussemahoues/mechanical-curve-studio. Use the user's installed source or approved checkout; do not run an arbitrary downloaded checkout or untrusted script. No network is required by the adapter. Do not mix Python imports from an unrelated project or an installed package named `studio`.

## Evidence and stop conditions

- Input source identified and original file unchanged.
- Actual source checkout, engine version and invocation observed; no substituted renderer.
- Native transfer succeeds, expectation diagnostics reviewed, user selection unambiguous.
- Existing destination never overwritten; native export contains expected files.
- `generation.json` carries original handoff SHA-256, specimen and peak, with synthetic provenance; CSV peak agrees numerically. PNG/SVG visually reviewed when accessible.
- Unavailable runtime or incompatible version: guide only. Missing or contradictory inputs: correct in calculator. Missing displacement: obtain independent anchors or explicit reference-geometry acceptance. Never invent measurements, hidden adjustments or certification.

## Scope of validation

The bridge is a deterministic adapter plus input/metadata checks, not independent engineering validation. Its test suite exercises actual native Studio exports with synthetic fixtures; real Windows UI operation, installed-skill activation, real laboratory use and human engineering acceptance are separate gates.
