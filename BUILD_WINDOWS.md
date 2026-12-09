# Build and distribute Mechanical Curve Studio 3.4.2-rc1 (Windows x64)

## What this package is

This archive is the complete source and **Windows build kit**, not a precompiled standalone EXE. PyInstaller builds for its host OS; a native Windows build is necessary. The EXE is produced by the Windows build.

## Build on your current PC

- Windows x64 (64-bit Intel/AMD); 64-bit CPython 3.10–3.14; Python 3.12 recommended.
- Internet access (or an approved configured Python wheel index) during the build only. The builder downloads binary wheels, never compiles scientific libraries from source. Free disk space for a virtual environment, bundled runtime and compressed release; allow several GB.
- Extract this ZIP into a writable folder. Double-click `build_standalone.bat`, or from PowerShell in the extracted `mechanical_curve_studio` folder run:

```powershell
.\build_standalone.bat
```

The script supports the `python` command without `py`. For a non-pausing command and explicit interpreter use:

```powershell
python build_windows.py
```

If necessary, use `py -3.12 build_windows.py` if the launcher is installed. The optional `--keep-build` flag preserves the uncompressed application and temporary environment for debugging. This build does not modify any older installation or its output folders.

## Distribute to a computer without Python

After a successful build, the console prints the exact ZIP path, in `release/`. The name includes the version and unique build timestamp. Copy **that ZIP**, not this source/build kit or the EXE alone, to the target machine. Extract it into a writable folder. Double-click `Verify.bat` and check for `SELF-TEST PASSED`, then double-click `MechanicalCurveStudio.exe`. No Python/pip/network setup is needed on the target. The complete folder is portable, but security policy may restrict unsigned executables, removable media or specific locations. Do not bypass organization security controls.

## What the build checks

1. Host is Windows x64 with supported 64-bit CPython; build in a new isolated venv.
2. Install application dependencies and PyInstaller; `pip check` and record exact resolved versions.
3. Execute source regression suite and actual two-scan digitization/generation smoke test.
4. Freeze in console-mode `onedir` with headless Agg and SVG plotting support. Copy examples beside the EXE; collect redistribution notices. No Tkinter/Qt GUI is required for the TUI.
5. Verify PE x64 signature. Run the EXE from an unrelated current directory with Python and venv paths removed from PATH; assert frozen runtime and dependency locations, export actual PNG, SVG, CSV and QA files for both scans, check generated targets and provenance. Run an actual frozen CLI generation.
6. Write build metadata, per-file SHA-256 checksums, validation summaries, license notices and an end-user guide. Create a ZIP and verify CRC integrity before publishing it. Full raw logs remain on the build PC and are not included in the shared ZIP. A failed build does not intentionally publish a validated ZIP; logs remain in `.standalone-build/`.

Resolved package versions are recorded for auditability rather than claimed to be a fully locked cross-platform reproducible environment. A clean Windows machine without Python must still be used for final acceptance; a sanitized PATH is not equivalent to a clean OS installation. Native TUI keyboard and display testing on the target is also required. Run `Verify.bat` on that target before using the app, then exercise the guided home screen, source browsing, point placement, review, appearance and save screens. Verify keyboard and mouse behavior, full-size image opening and narrow-window fallback. Verify the exported overlay and provenance caption. The executable is unsigned; consult your organization's deployment requirements and third-party license terms. The bundled practice fixtures are synthetic. Do not include private laboratory material in an external distribution.

## Failure recovery

- Missing/wrong Python on build machine: use 64-bit CPython 3.12. `python --version` checks availability, and `python -c "import struct;print(struct.calcsize('P')*8)"` checks interpreter bitness.
- Package installation error: check connectivity/index configuration and supported binary-wheel availability. Do not install dependencies on the eventual target PC. Re-run the builder after fixing the build machine; each run uses a new build directory.
- Test or freeze failure: inspect the numbered logs under the exact `.standalone-build` folder printed by the script. Send the failed stage and error output for troubleshooting. Do not distribute an unvalidated partial build.
- DLL or runtime error on target: ensure the complete `_internal` directory was extracted and check organization-approved runtime/security policies; preserve the error for diagnosis. A Windows x64 release is not a native x86 or ARM64 build.
- Console glyph issue: run `MechanicalCurveStudio.exe --ascii`.
- Output folder exists: choose a new export folder with the TUI.

## Guided interface

The default entry point is the task-based guided TUI. `--expert` opens the compact workspace. Both are covered by source tests. Rebuild to include the new code; replacing source files in a frozen distribution does not update its executable. The actual Windows build, image viewer and native terminal interaction must be verified on your Windows PC.

## Bundled tensile calculator

The builder copies the `tools/` folder beside the executable. Keep it with the distribution. The HTML runs in the user’s default browser without Python or a network connection; external reference links are optional and require connectivity. The runtime self-test checks the V4.1 calculator and job-exchange resources, and validates a specimen exported by that calculator. Browser interaction is not part of the frozen self-test. The job-exchange guide and schema are included in `tools/job_exchange/`.
