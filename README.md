# Mechanical Curve Studio 3.4.2-rc1

Offline engineering chart and tensile calculation toolkit for reconstructing load-deformation charts from scans and creating explicitly illustrative curves from reference data. The guided interface is the default. The expert workspace and CLI remain available.

## Features

- Guided terminal workflows and an expert CLI for digitizing existing load–deformation plots.
- Calibrated numerical reconstruction with explicit source-review flags and overlay verification.
- Template-based illustrative curves, independent physical targets and adjustable axis ranges.
- Configurable chart styling, independent grid/line weights and editable SVG export.
- Offline browser-based tensile calculation solver with bidirectional fixed/calculated cells, editable canonical JSON jobs and LLM-assisted source extraction.
- A native Windows build pipeline with bundled-runtime self-testing.

![Synthetic practice chart](examples/generated_demo/curve.png)

**Scope:** use reconstructed traces as approximate derivatives of their source, and generated curves only as illustrations. Do not use either as fabricated measured laboratory data or as proof of conformity.

## Open the application

**Portable Windows application:** extract the complete distribution into a writable folder, run `Verify.bat`, then double-click `MechanicalCurveStudio.exe`. Keep `_internal`, `examples`, `tools` and the EXE together. No installed Python or Internet is required on the receiving Windows x64 PC.

**Source/build kit:** this archive is not a compiled executable. On a Windows x64 build PC with 64-bit Python, run `build_standalone.bat`. See [BUILD_WINDOWS.md](BUILD_WINDOWS.md). Only distribute the ZIP produced in `release/` after validation succeeds.

**Run the source directly:** install the dependencies from `requirements.txt` in a Python 3.10+ environment, then run `python launch.py`.

## Quick start

The home screen offers a tensile calculator and three chart tasks: **Reproduce a scanned chart**, **Create an illustrative curve**, and **Chart appearance**. Use the arrow keys or Tab to select, Enter to choose or edit, Left/Right to adjust a number, and Esc to go back. Click action rows where terminal mouse support is available. A `>` marker and highlighting identify the selected action. No function keys are necessary. Make the terminal wide (at least 100 columns and 28 rows recommended) for the side-by-side context panel. Narrow terminals retain a scrollable action list and contextual hints.

The application never silently loads a sample into a new job. Use a practice example deliberately to learn the workflow. Returning home retains session inputs; starting a new job requires confirmation. A completed export is never overwritten. F12 returns directly to the workspace menu; F4 opens the tensile calculator pane.

### Start with the tensile calculator

1. Choose **Tensile calculator** on the home screen, then **Open tensile calculator**. Your default browser opens the bundled offline HTML.
2. Set the material context and hypothetical specimen values, or load a job in the **Job workspace**. Use **Choose JSON** or paste the canonical JSON, choose **Validate JSON**, review the results and **Apply as editable draft**. Save an editable job to resume later. For an LLM-prepared job, copy the preparation prompt and supply the relevant source documents to your LLM; import its returned JSON locally. The independent solver checks expected results without overwriting them.
3. In **Continue in Curve Studio**, select the specimen and click **Export specimen to Curve Studio**.
4. Return to the terminal. Choose **Import tensile scenario**, select the downloaded JSON (the file browser starts in Downloads if present), then choose the specimen. This explicitly starts a new illustrative job; any previously exported files and the digitization workspace are kept.
5. Choose a digitized reference shape. The maximum load (Fmax) is prefilled in kN. Enter peak and fracture-onset displacement independently if known; otherwise the template retains its displacement geometry. Calculate, review, set appearance and save.

The importer accepts the calculator’s `plate-tensile-training-qa/1.0` export, validates units and Fmax = Rm × S0 / 1000, and rejects unresolved or conflicting specimen calculations. No conversion from post-fracture elongation A or Lu to chart displacement is attempted. `generation.json` retains the source hash, specimen identity, imported Fmax and actual model peak. All generated curves remain explicitly illustrative. Built-in material references have not been independently verified.

**Planned calculator V5:** [material library roadmap](docs/TENSILE_V5_ROADMAP.md) — extensible plate reference datasets, persistent custom profiles and reproducible jobs. This is a development plan, not released functionality.

The bundled calculator is V4.1. The editable job contract is `plate-tensile-job/1.0`; see [job workspace guide](tools/job_exchange/README.md), [schema](tools/job_exchange/plate_tensile_job.schema.json), [blank template](tools/job_exchange/plate_tensile_job_template.json), and [LLM preparation prompt](tools/job_exchange/tensile_job_llm_prompt.txt). The job format is imported in the calculator; use its specimen export for Curve Studio. The calculator and TUI are separate local windows; there is no server, live IPC or automatic browser-to-EXE launch. The JSON handoff is intentional and auditable.

### Reproduce a scanned chart

1. Select a source image using the file browser (PNG, JPEG, WebP, BMP or TIFF). Use a clear scan with all four corners of the plotted area. Direct PDF import is not supported; first extract an image or use original machine data if available.
2. Enter the rightmost horizontal-axis value in mm and the top vertical-axis value in kN exactly as printed. The tool assumes linear zero-based axes. Open the original image when needed.
3. Select **Mark corners and guide points**, or load a guide previously created for this exact scan. The built-in practice samples are independently generated synthetic inputs with matching guides. A same-sized image alone does not prove registration.
4. Follow the five calibration stages: four corners (bottom-left, bottom-right, top-right, top-left), initial rise, main curved section, terminal drop and optional tail. Click a cell or move the cursor to position it; Enter marks a point. Zoom and use smaller cursor increments for accurate placement. Tab opens the action menu, where Enter activates Next step, Undo, Zoom, Select/Replace and other operations. Esc returns from the menu to cursor movement; Esc from cursor movement cancels without applying edits. The viewer shows a shaded scan on compatible terminals and a character fallback elsewhere. It is downsampled; use the full-size original and exact pixel positioning if needed.
5. Choose **Reconstruct and review**. Open the full-size original/trace comparison. Red marks the reconstructed trace and amber identifies estimated or weak-evidence points. Use Correct guide points or Fine-tune tracking if the trace is wrong. Confirm review only after comparing the trace with the source. This confirmation is not laboratory acceptance or certification.
6. Choose a destination folder and a new folder name (the default is automatically generated). Save. Use the completion screen to open the PNG or the output folder.

**Export:** `curve.svg`, `curve.png`, `points.csv`, `overlay.png`, `calibration.json`, `quality.json`. The original scan is the authoritative evidence; the reconstruction is approximate. The exported quality status remains review-required even after the operator confirms comparison.

### Create an illustrative curve

1. Choose a bundled reference shape, a prior digitized export folder, or the last reconstruction saved in this session. The bundled shape preview displays the original peak and drop coordinates. Generated curves cannot be used as original digitized templates.
2. Enter at least one known physical target: maximum load, displacement at maximum load, or displacement when the final drop begins. Unspecified values follow the reference's geometry and scaling rules. In physical-values mode, blank axis limits automatically fit the entire curve; reveal Axis limits if exact display ranges are required. Alternatively select **Scale to axes** and enter both new axis maxima; this changes physical coordinates proportionally, not just tick labels.
3. Choose **Calculate illustrative curve**. Verify the computed anchors and preview. Correct incompatible values in place; the tool rejects clipping and invalid anchor order.
4. Continue to save, choose the destination and save. The generated chart retains a small neutral provenance caption below the graph, not a red watermark.

**Export:** `curve.svg`, `curve.png`, `points.csv`, `generation.json`, `render_config.json`. These are deterministic template-derived illustrations, not measured test results or validated constitutive material simulations. The reference geometry and input targets do not establish actual mechanical behavior.

### Chart appearance (independent pane)

Open **Chart appearance** from Home, a review screen or the save screen. These settings apply to both workflows without changing numerical coordinates. Start from a preset and adjust line thickness with Left/Right (0.05 pt increments) or enter exact values with Enter.

| Preset | Curve | Border | Main grid | Small grid | Tick marks |
|---|---:|---:|---:|---:|---:|
| Standard report | 0.85 | 0.65 | 0.55 | 0.40 | 0.80 |
| Fine laboratory | 0.25 | 0.25 | 0.20 | 0.12 | 0.25 |
| Bold printing | 1.50 | 1.00 | 0.60 | 0.30 | 0.80 |

Units are typographic points. Zero main/small gridline or tick weight hides that element. Curve and border weights must be positive. Size and export quality expands the chart dimensions, axis subdivisions and PNG resolution. The default is 5.8 x 5.2 inches, 600 DPI, with a 40-megapixel nominal raster guard. The terminal sketch shows shape, not precise stroke thickness. Choose **Open full-size chart preview** to render the actual style in the system image viewer (a labelled illustrative sample is used only in the Appearance pane when no current curve is available). Save or load a reusable appearance JSON file if desired.

## Optional shortcuts and troubleshooting

| Action | Control |
|---|---|
| Choose / edit | Enter |
| Select / scroll | Up/Down, Tab/Shift+Tab |
| Adjust numerical value | Left/Right |
| Cancel / back | Esc |
| Reproduce / Create / Appearance / Help | F1 / F2 / F3 / F9 |
| Recalculate on numerical/review screen | F5 |
| Close with confirmation | F10 / Ctrl+C |
| Calibration cursor | Arrow keys or click; Enter marks; Tab selects action menu |
| Calibration quick controls | N next, U undo, B previous, +/- zoom, [ ] cursor step, P select, R replace, J exact pixel |

If plot glyphs or shaded cells are unclear, use Help and preferences to switch plot characters or scan display. ASCII plotting is the default. The terminal host controls font and color support. Full-size previews are saved as temporary PNGs; Windows opens the default viewer when available. If a viewer cannot launch, the application reports the file path. The CLI and export do not require a graphical desktop. The file browser supports navigation, refresh and direct path entry for other drives. Saving cannot overwrite an existing export directory; change the new folder name instead.

## Agent Skill: Mechanical Curve Studio Assistant

The [Mechanical Curve Studio Assistant](skills/mechanical-curve-studio-assistant/SKILL.md) guides operators through the actual tensile calculator and Studio workspaces. It is an orchestration layer, not a second calculation solver or renderer. It supports job preparation and review, calculator-to-Studio transfer, digitization guidance, template selection, appearance settings, troubleshooting and native export verification.

- For a skill-capable AI host, package the [skill directory](skills/mechanical-curve-studio-assistant/) as a ZIP containing that single directory, and import it using the host's supported custom-skill mechanism. For a filesystem-based host, use its documented skill installation location.
- Example request: "Use Mechanical Curve Studio to validate my tensile job and generate an illustrative curve." An editable `plate-tensile-job/1.0` must first be reviewed in the calculator; export the selected specimen as `plate-tensile-training-qa/1.0` for Studio.
- The assistant can guide a Windows operator without source access. To automate native exports, it needs an authorized local source checkout with the Studio dependencies installed. It does not substitute a renderer if Studio is unavailable.

From the repository root, with dependencies installed, inspect the bundled synthetic handoff:

```sh
python skills/mechanical-curve-studio-assistant/scripts/studio_bridge.py --studio-root . --job tools/job_exchange/example_curve_handoff.json inspect
```

Generate a native illustrative chart with explicitly selected reference and illustrative displacement targets:

```sh
python skills/mechanical-curve-studio-assistant/scripts/studio_bridge.py --studio-root . --job tools/job_exchange/example_curve_handoff.json generate --specimen T01 --reference 1 --peak-displacement 20 --fracture-displacement 28 --out output/assistant-demo
```

Run the adapter integration tests:

```sh
python skills/mechanical-curve-studio-assistant/scripts/test_studio_bridge.py --studio-root .
```

See the [operator workflow](skills/mechanical-curve-studio-assistant/references/studio-workflow.md) and [framework](skills/mechanical-curve-studio-assistant/references/framework.md). Generated curves remain explicitly illustrative; source expectation agreement and actual material conformity are different questions. The assistant adapter has passed local integration tests against Studio 3.4.2-rc1; actual installed-skill activation remains unverified.

## Expert workflow and automation

The compact, shortcut-driven workspace remains available with `python launch.py --expert` or `MechanicalCurveStudio.exe --expert`. It retains F1-F10, direct path edits, calibration and export controls. The guided workflow is recommended for new operators; the expert/CLI routes require independent source review by the operator.

The CLI supports batch processing. See [docs/CLI.md](docs/CLI.md) for detailed commands. For example:

```sh
python digitize.py digitize examples/scan_1.webp --config examples/curve_1.json --out output/source_01
python digitize.py generate --template examples/result_1/points.csv --reference-config examples/curve_1.json --peak-load 165 --peak-displacement 22 --fracture-displacement 38 --x-max 42.5 --y-max 180 --out output/illustration_01
```

The built executable exposes `--cli digitize`, `--cli generate`, `--cli render`, `--self-test`, `--version`, `--expert` and `--braille`. The optional graphical Matplotlib calibration CLI is not bundled; use the guided or expert TUI calibration instead.

## Verification and limitations

- Source regression and numerical self-test records: `docs/TEST_RESULTS.txt` and `docs/SELF_TEST_SOURCE.json`. The test suite exercises both scans, numerical anchors, style rendering, native key handling, guided flows, review gates, recovery and mouse callbacks. See `tools/job_exchange/TEST_RESULTS.txt` for the browser job-exchange checks. No live end-user study or native Windows session was performed in the preparation environment.
- Native Windows rendering, mouse interaction, image viewer integration and the standalone build must be checked on the target PC.
- This is not original machine-data recovery, an instrument interface, automatic material-property determination, a validated mechanical model, or certification of a report. It handles one ordered trace with linear zero-based axes and a single terminal drop. Manual or obscured portions are estimated.
- All bundled practice images and their numerical derivatives are independently generated synthetic fixtures; see [fixture generation](examples/README.md). Keep real laboratory scans, reports and jobs outside version control unless redistribution is authorized.

See [CLI reference](docs/CLI.md) and [integration guide](docs/TENSILE_INTEGRATION.md).

## Development and verification

Run `python -m unittest discover -s tests -v` and `python standalone.py --self-test` after installing `requirements.txt`. The included GitHub Actions workflows run source tests and provide a manually triggered Windows distribution build. They have not yet been executed on GitHub. See [release validation](docs/RELEASE_VALIDATION.md).

## Distribution and licensing

Repository release candidate: licensing and redistribution rights require maintainer review before public publication. No open-source license has been assigned yet. Third-party libraries and reference materials retain their applicable terms.
