# Repository candidate validation

- Python source regression: 40/40 passed on Linux with the independently generated practice fixtures.
- Runtime self-test: passed on Linux, including digitization, generation, export, and tensile specimen JSON handoff. See `SELF_TEST_SOURCE.json`.
- Browser calculator: byte-identical to the tested V4.1 calculator, with 38 prior Chromium checks documented in `../tools/job_exchange/TEST_RESULTS.txt`. Those browser checks were not rerun for this source candidate.
- Example source images and outputs are synthetic. No original laboratory scans, their derivatives, or screenshots of them are included.
- GitHub Actions, native Windows build, clean-machine runtime and end-user tests remain pending. No public release or licensing approval is implied.
