# Mechanical Test Curve Digitizer

**Portable Windows edition:** replace `python digitize.py` in the commands below with `.\MechanicalCurveStudio.exe --cli`. The packaged console uses the guided source setup and point marking for calibration (F8 in expert mode); its optional desktop mouse calibration is not included. The installation commands apply only to running from source. Example paths are relative to the extracted application folder.

A local, guided raster-to-vector Python tool for scanned single-trace load-deformation graphs with linear, zero-based axes. Reconstructs a curve from actual image evidence wherever visible; it does not recover original machine measurements or certify test results.

## Install

Python 3.10+ recommended. From the extracted directory:

```sh
python -m venv .venv
```

Activate `.venv\Scripts\Activate.ps1` (Windows PowerShell) or `source .venv/bin/activate` (Linux/macOS), then:

```sh
python -m pip install -r requirements.txt
```

If Windows uses the `py` launcher, replace the first `python` command with `py -3`.

## Reproduce the supplied examples

```sh
python digitize.py digitize examples/scan_1.webp --config examples/curve_1.json --out output/curve_1
python digitize.py digitize examples/scan_2.webp --config examples/curve_2.json --out output/curve_2
```

The examples are independently generated synthetic practice scans, not laboratory data. `examples/result_1` and `examples/result_2` are digitization outputs from these fixtures. They retain explicit practice provenance.

## New scans

Use a crisp PNG/JPEG/WebP crop containing the complete plot; avoid rescaling after calibration. This tool does not directly open PDFs. If possible, export original vector paths or machine CSV first. On a local desktop with a working Matplotlib GUI backend:

```sh
python digitize.py calibrate my_scan.png --x-max 40 --y-max 160 --out my_scan.json
python digitize.py digitize my_scan.png --config my_scan.json --out output/my_scan
```

1. Click the four plot corners in this order: bottom-left, bottom-right, top-right, top-left. Perspective correction maps the four intersections to the corresponding engineering values.
2. Click a short ordered polyline for the initial rise, including the origin and the first smooth-body point. Press Enter. This is explicitly estimated, especially if it overlaps the axis.
3. Click sparse guide points along the body (typically 6-15 additional points), increasing image x and ending at the onset of fracture/drop. Press Enter. The code finds the local image ridge within the guide search band.
4. Click at least two further points along the terminal drop, increasing image y; end near the baseline. Press Enter.
5. Optionally click further terminal-tail points; press Enter to skip or finish.
6. Review `overlay.png` before using `curve.svg` in a report. Adjust guide coordinates or search band in the saved JSON and rerun if necessary.

The GUI calibration command requires a graphical desktop. Its window/click behavior was not exercised in the headless validation environment. Alternatively, manually edit a copy of an example JSON file and use the digitize command; that path was tested. Do not reuse a pixel-coordinate config on a different scan merely because its dimensions match; check the calibration and guide points on the new image.

## Configuration

`corners_px`: four pixel coordinate pairs ordered BL, BR, TR, TL. `x_max`, `y_max`: positive physical maxima in mm and kN. `image_size_px`: optional width, height guard. `segments`: ordered list of manual, `ridge_x`, and `ridge_y` segments with shared endpoints. `points`: guide coordinates in original image pixels (top-left origin). `ridge_x` traces by x; `ridge_y` traces by y. For a region that cannot be reliably recovered, split segments and use `manual`, explicitly estimated.

Useful settings on ridge segments:

- `band_px` (default 7): half-width of search corridor. A narrower correct guide beats an indiscriminately wide search.
- `offset_step_px` (default 0.5): candidate spacing; subpixel refinement follows. Subpixel spacing is not a claim of subpixel source accuracy.
- `smooth_window_px` (default 13): gentle Savitzky-Golay smoothing window, in samples (approximately pixels). Reduce near meaningful local irregularities.
- `weak_evidence_threshold` (default 0.7): image-contrast threshold, not a calibrated confidence probability.
- `guide_weight`, `continuity_weight`, `max_offset_change_px`, `endpoint_weight`: tune tracking only if necessary.

Optional report settings: `title`, `x_label`, `y_label`, `x_tick_labels`, `y_tick_labels` (six strings each), `figure_inches`, `dpi` (default 600). Examples use the original printed tick labels rather than rounding newly computed ticks.

## Outputs

| File | Use |
|---|---|
| `curve.svg` | Editable vector chart, clean report insert; text uses DejaVu Sans |
| `curve.png` | 600 dpi white-background image by default |
| `points.csv` | Ordered pixel and physical coordinates, point-level provenance and ridge contrast |
| `overlay.png` | QA: red traced path, orange manual/weak/edge points |
| `quality.json` | Source SHA-256, estimated peak, tracking diagnostics and review-required status |
| `calibration.json` | Exact saved parameters for reproducing the reconstruction |

Render charts again from the extracted CSV without running the digitizer:

```sh
python digitize.py render output/curve_1/points.csv --config examples/curve_1.json --out output/restyled
```

For integration, import `reconstruct(image_rgb(path), cfg)` from `digitize.py`; it returns pixel coordinates, engineering coordinates, provenance labels, ridge contrast and segment diagnostics. `render_chart` renders ordered coordinates. Never sort the CSV by displacement: this changes the order of vertical or backward-moving segments.

## Method and fidelity controls

Neutral-ink ridge detection suppresses colored stamp ink and long row/column artifacts, followed by PCHIP guide construction, guide-relative dynamic programming, local parabolic subpixel refinement and limited smoothing. Horizontal and vertical tracing are handled separately to preserve the steep fracture drop. The initial rise and tail are explicitly manual where the source is ambiguous. The smoothing deviation is against the extracted ridge, not against the original test data. The quality file always remains `review_required`; no automatic acceptance or certification is implied.

Check all guide endpoints, grid crossings, stamp overlaps, peak region and drop. Weak ridge contrast and search-band saturation are flags, not exhaustive error detectors. If a section is obscured, report it as estimated or retain the original scan; don't fabricate precise measurements. The supplied images are low-resolution scans. A high-DPI export changes print quality, not the accuracy of the original measurements.

## Tests

```sh
python -m unittest discover -s tests -v
```

Four tests cover perspective calibration, synthetic curved ridge tracking, synthetic vertical ridge tracking and both example scans. Tested in the provided Linux runtime with Python, NumPy 2.3.5, SciPy 1.17.0 and Matplotlib 3.10.8. Both examples are included with their generated overlays for inspection. The GUI and other laboratory chart layouts are not validated. No absolute measurement uncertainty can be established without original test-machine data.

## V2: generate an illustrative curve from numeric targets

The original digitization commands remain available. The new `generate` command reuses the ordered shape of a previously digitized reference curve. It does **not** predict mechanical properties or generate new measured data. Template-generated charts carry one neutral caption below the plot, plus machine-readable provenance in every CSV row and `generation.json`. They are suitable for illustrations, simulations, training and report-layout tests, not as substitutes for laboratory records or acceptance evidence.

### Mode A: target physical values

Provide one or more of these values: maximum load (kN), displacement at maximum load (mm), or displacement at the onset of the terminal drop (mm). Axes are automatically resized independently unless you provide explicit limits.

```sh
python digitize.py generate --template examples/result_1/points.csv --reference-config examples/curve_1.json --peak-load 165 --peak-displacement 22 --fracture-displacement 38 --x-max 42.5 --y-max 180 --out output/model_1
```

To change only the peak load, leave other inputs unspecified:

```sh
python digitize.py generate --template examples/result_1/points.csv --reference-config examples/curve_1.json --peak-load 175 --out output/model_2
```

When one displacement target is supplied, the horizontal scaling is uniform. If both displacement targets are supplied, the x-axis transformation is continuous, piecewise-linear, with a potential slope change at the peak. This preserves the ordered vertical drop and local irregularities but changes the model geometry; it is not a physical constitutive model. An unspecified load or displacement remains at its reference value or scales according to the selected anchor. Automatic plot limits preserve the approximate reference fractional margins and round upward. Explicit limits must contain every point, including the terminal tail. Fracture displacement means **drop onset**, not maximum displacement at the end of the tail.

### Mode B: scale the complete curve to different axis maxima

```sh
python digitize.py generate --template examples/result_2/points.csv --reference-config examples/curve_2.json --scale-to-axes --x-max 45.22 --y-max 183.4 --out output/model_3
```

This preserves the curve's relative position and shape in the plot, and recalculates all tick labels. It does not set the peak load to the vertical axis maximum. Do not combine this mode with target anchors. In Mode A, axis maxima affect the display only, not target values.

### Output and traceability

Use a new or empty output directory. `curve.svg` and `curve.png` are model charts; `points.csv` is the generated series (not measurement data); `generation.json` records input targets, both axis maxima, reference SHA-256, achieved anchors, model limitations and source type; `render_config.json` preserves the model display settings. Re-render with:

```sh
python digitize.py render output/model_1/points.csv --config output/model_1/render_config.json --out output/model_1_restyled
```

The V2 renderer preserves the synthetic warning based on either CSV provenance or saved configuration, including on a re-render. It rejects clipping of generated coordinates. The template and reference calibration must match; the calibration identifies the onset of the terminal ridge_y drop. Use an ordered digitized reference (including the labelled practice fixtures), not a curve produced by the template-generation engine. The supplied examples are not a material model and should not be assumed representative of a new test specimen.

The included `examples/generated_demo` demonstrates Mode A. V2 tests cover exact anchors, automatic axes, normalized scaling, single displacement targets, invalid inputs, SVG metadata/provenance, and the existing four digitization tests. Desktop click calibration remains untested in this headless runtime.
