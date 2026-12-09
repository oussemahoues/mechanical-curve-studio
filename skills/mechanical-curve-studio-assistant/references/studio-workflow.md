# Operating Mechanical Curve Studio

Reference interface: 3.4.2-rc1, calculator 4.1. The project source is at https://github.com/oussemahoues/mechanical-curve-studio. For the installed version, consult `README.md`, `docs/TENSILE_INTEGRATION.md`, `docs/CLI.md`, `docs/STANDALONE_USER.txt` and `tools/job_exchange/README.md`. Do not presume that untested versions implement the same controls. This guide uses their actual menu labels.

## A. Calculator to Studio (guided Windows path)

1. Open `MechanicalCurveStudio.exe` (keep its complete portable directory). From Home choose **Tensile calculator** (F4), then **Open tensile calculator**. Alternatively open `tools/tensile_calculator.html` in a browser; it works offline.
2. In Job workspace, use **Choose JSON** or paste canonical JSON. Click **Validate JSON and preview checks**. Inspect expected versus calculated values. Click **Apply as editable draft**, correct inputs or source discrepancies only with evidence, and **Check current job**. Save the editable job if desired. Do not treat source calculation review as test certification.
3. Choose the specimen in the calculator and click **Export specimen to Curve Studio**. This is a QA snapshot with `schema_version: plate-tensile-training-qa/1.0`, not the editable job schema. Review errors and any expected-value differences before exporting. The illustrative handoff contains a specimen ID, Fmax, Rm, S0, modes, units and checks. A browser export may still contain source expectation discrepancies; do not use it until resolved. For legacy QA snapshots with no source review, distinguish numeric Fmax validation from source verification.
4. Return to Studio (F4). Select **Import tensile scenario**. Browse to the export (usually Downloads), choose the JSON, then **Start new illustration from [ID]**. This replaces the unsaved illustrative workspace, not saved exports or the digitization workspace. Fmax is populated automatically; displacements are not inferred.
5. Choose **Reference shape 1**, **Reference shape 2**, **Use my last reconstructed curve** (if available), or **Browse for a digitized export folder** (contains `points.csv` and `calibration.json`). Built-in examples are practice references; choose deliberately. Never use generated curves as original digitized templates.
6. Keep **Scaling method: Physical values**. Verify **Maximum load** equals imported Fmax. Enter **Displacement at maximum load** and/or **Displacement when drop begins** only if provided independently; both blank retains reference geometry, one scales x uniformly, two use piecewise scaling. If setting **Axis limits**, the rightmost/top values must contain the whole curve. Changing axis ranges in this mode is not a change to the physical targets.
7. Select **Calculate illustrative curve**. Inspect peak, drop and plot preview. F3 opens **Chart appearance**; choose fine laboratory/standard/bold printing or adjust individual widths, dimensions and DPI. Use **Open full-size chart preview**. Return to review and select **Continue to save**, choose a new folder and save. Inspect the PNG, SVG and `generation.json`; never remove the illustration caption or metadata. F12 opens Home; F9 Help. Use arrow keys/Tab, Enter, Esc; mouse where supported.

## B. Actual source adapter (automated when authorized)

Use a trusted checkout of the project with dependencies already installed from its `requirements.txt` (Python 3.10+, NumPy, SciPy, Pillow, Matplotlib, prompt_toolkit). Do not install or clone without authorization. The adapter is in `scripts/studio_bridge.py`; pass `--studio-root` and `--job` before the subcommand. `inspect` uses the native importer and reports each specimen, blocking diagnostics and source-review status. `generate` uses the native `Workspaces` API and retains Studio's job provenance in `generation.json`. It refuses an existing output path. Examples:

```sh
python scripts/studio_bridge.py --studio-root /studio --job /jobs/specimen.json inspect
python scripts/studio_bridge.py --studio-root /studio --job /jobs/specimen.json generate --specimen T01 --reference 1 --peak-displacement 20 --fracture-displacement 28 --out /output/T01
python scripts/studio_bridge.py --studio-root /studio --job /jobs/specimen.json generate --specimen T01 --reference 2 --retain-reference-displacement --preset 'fine lab' --out /output/T01-reference
```

- `--reference 1` or `--reference 2` selects bundled example pairs. For custom reference, supply `--template /digitized/points.csv --reference-config /digitized/calibration.json` instead. Neither is automatically chosen. `--x-max`, `--y-max` optionally constrain axes; `--style` loads an existing Studio style JSON, or `--preset` selects `standard`, `fine lab`, `bold print`. The two style options are exclusive. `--retain-reference-displacement` is an explicit authorization for leaving both horizontal targets blank, not an option to use alongside independent targets.
- Only pass paths actually accessible to the execution host. For PowerShell quote paths with spaces; use the active environment's Python. Inspect reported `engine_version`, `source_sha256`, `specimen_id`, model anchors, and `output` before claiming success. Open the resulting PNG for visual review. If no trusted source is accessible, give section A instructions; do not fabricate a checkout or output.
- This is not a frozen-EXE adapter. `--cli generate` in the portable EXE is useful for manually specified numerical targets but does not import a job or attach the full native tensile context. For job-derived curves use the guided import or source bridge.

## C. Digitize or restyle existing sources

For scans choose **Reproduce a scanned chart** (F1), browse image, set printed axis maxima (mm/kN), mark corners BL, BR, TR, TL and ordered initial/body/drop/tail guides or load a guide created for the same image. Choose **Reconstruct and review**, open trace comparison, correct as needed, confirm only after comparing the source, then save. If a matching guide already exists, use Studio CLI with explicit paths:

```sh
python digitize.py digitize scan.png --config matching-guide.json --out new-output
```

The portable equivalent is `MechanicalCurveStudio.exe --cli digitize ...`. For restyling a prior output, use the native `render` command with its config and new output directory, or the Appearance pane. Keep original points, provenance and metadata; don't present a restyled file as a new measured test. See CLI docs for exact options. Digitization is approximate and source review is required. A PDF must first yield a suitable plot image; no direct PDF import. Real machine data should remain authoritative.

## D. Common blockers

| Symptom | Action |
|---|---|
| Editable job rejected by Studio | Import in calculator, validate and export selected specimen |
| Fmax inconsistent with Rm × S0 | Reopen calculator and resolve the actual inputs/equations; do not edit export values by hand |
| Expected vs computed disagreement | Review source evidence and reconcile transparently; preserve original expectation |
| More than one specimen | Confirm exact ID or request separate exports for all |
| Axis clipping or reversed displacement anchors | Correct limits or independent anchors; do not override engine checks |
| Missing template | Select known bundled shape or a matching original digitized export |
| No local source execution | Guide via F4/TUI; do not claim a generated result |
| Stress–strain diagram requested | Use calculator's Reference pane for a schematic; it is not a recovered measured stress–strain curve |
