# Tensile calculator V5 — material library roadmap

**Status:** Planned; not implemented or approved for material acceptance.  
**Baseline:** calculator V4.1 in Mechanical Curve Studio 3.4.2-rc1, repository commit `a6d8141b9c521b29960d0111461838028bd70645`.  
**Release scope:** calculator V5.0; subsequent library expansion independently versioned.  
**Work tracking:** milestone checkboxes below are the implementation backlog, not a report of completed tests.

## 1. Outcome and scope

Replace the hardcoded EN steel lookup with a source-governed, extensible plate-material library and a generic deterministic resolver. Users must be able to select a known material, enter plate dimensions and test context, inspect the resulting reference requirements, or create/import/reuse a custom material. Keep the standalone offline browser workflow, editable jobs and the existing Curve Studio transfer.

This is an engineering training and calculation-review tool. A specification comparison is not certification, a measured result, a material release or proof of fitness for service. Reference minima are not expected measured values. Hypothetical inputs must stay visibly distinct from source requirements and source-reported calculation expectations.

### Preserve the V4.1 baseline

- Single specimen by default; support 1–20 specimens and all twelve Fixed/Calculated cells, including b₀ and t₀. No silent overwriting of fixed inputs.
- Existing bidirectional solver, conflict/redundancy suggestions, missing-input guidance, geometry and gauge modes, yield-definition handling, screening alerts, reference pane and live illustrative diagrams.
- Custom context form and `plate-tensile-profile/1.0` AI-assisted import.
- Job workspace: validate, preview, explicitly apply, retain independent calculated expectations, retain/invalidate cell evidence appropriately, save and restore; legacy QA import.
- Training QA JSON/Markdown and TSV exports; preserve `plate-tensile-training-qa/1.0` Curve Studio handoff and its illustrative provenance. Only Fmax transfers; displacement remains independent.
- Offline HTML opened by the TUI; native Windows bundle, no server, no automatic AI calls, no mandatory browser storage or external network dependency.

See [current tensile integration](TENSILE_INTEGRATION.md), [job workspace](../tools/job_exchange/README.md), [calculator](../tools/tensile_calculator.html), [Python importer](../studio/tensile.py), [source tests](../tests/test_tensile.py) and [Windows build](../BUILD_WINDOWS.md).

## 2. Architecture and repository changes

Separate three responsibilities: product specification requirements; test-method configuration; universal algebraic solver. The material library and resolver own requirements/applicability, not specimen calculations. A source requirement is not a seed generator or a measurement.

Proposed source layout (final naming may follow maintainer conventions):

```text
tools/
  tensile_calculator.html           # generated, self-contained distribution
  material_library/
    README.md                       # authoring, verification, update policy
    manifest.json                   # dataset IDs, versions, hashes, status
    schema.json                     # library schema
    resolver.js                     # pure deterministic lookup
    datasets/
      en10025-2_2019.json            # only if lawful to distribute
    prompts/
      material_library_research.txt
  job_exchange/                     # retain existing v1 contracts/fixtures
    plate_tensile_job_v2.schema.json # proposed versioned successor
scripts/
  build_tensile_calculator.py        # deterministic offline embedding
tests/
  test_material_library.py          # discoverable by current unittest runner
  fixtures/material_library/        # synthetic or redistributable fixtures only
```

Use one maintained HTML source/template or clearly bounded generated sections with a deterministic build; do not maintain two independent copies of the solver or hand-edit generated library data. Keep the existing public calculator path unchanged. The builder embeds data and resolver into the HTML, validates the manifest and emits deterministic output. Retain a portable import path for user-held licensed data that is not distributable. No fetch of adjacent JSON at file:// runtime. No new runtime dependency without demonstrated need.

### Library contract (proposed `plate-tensile-library/1.0`)

| Record | Required information |
|---|---|
| Library | Stable library ID, schema and dataset version, product standard and edition/amendments, verification state, provenance, redistribution permission/status, content hash |
| Material | Stable profile ID, grade, steel number where applicable, explicit aliases, family, product form, delivery condition and applicable variants |
| Applicability | Product type, nominal thickness and width conditions, interval bounds and inclusivity, orientation rules, exclusions and source-backed footnotes |
| Requirement rules | Yield definition and permitted alternatives with conditions; yield min/max, Rm min/max, A minimum, Z minimum where specified; units, condition predicates, source references |
| Test configuration | Normatively referenced method/edition separately from selected method/edition; gauge basis (proportional coefficient or fixed length), specimen width and other relevant geometry, orientation and restrictions |
| Evidence | Standard/document title, edition, table/clause/page and footnote; field/rule IDs supported; URL or controlled-document locator; verification/review record |
| Missingness | Distinguish not specified, not applicable, unknown/unverified, and unresolved conflict; do not use zero or a generic null as a pass |
| Optional teaching settings | Explicit non-normative screening thresholds and illustrative defaults, separately identified from requirements; no invented statistical distributions |

Use explicit interval objects, not array positions tied to one material family. Allow independently conditioned rule sets for each property; yield, Rm and elongation thickness bands need not align. Exact grade/edition/condition resolution must be deterministic, with no first-match tie-breaking for ambiguous or overlapping rules. Normalize only declared aliases; a bare family is not an exact grade or toughness designation. Do not assume equivalent grades across EN and ASTM.

The resolver receives material identity, product form, standard/edition, delivery condition, parent plate thickness/width, and orientation/test context. It returns a resolved reference snapshot or a reasoned unresolved/ambiguous/not-applicable result. Explicitly identify an incompatible yield type, orientation or gauge basis; suppress that comparison rather than treating it as a failure or pass. Apply the EN width rule only where the selected source establishes it. Missing values, gaps, out-of-range conditions and contradictory sources never trigger fallback to a convenient grade.

## 3. Phased implementation backlog

### M0 — Baseline, source governance and scope (P0)

- [ ] Pin the current calculator and fixtures; inventory all consumers of `DATA.grades`, `DATA.bounds`, `DATA.thin`, `knownGrade()`, `builtIn()`, profile activation, reference checks, job serialization and QA export.
- [ ] Record current V4.1 behavior using synthetic browser and Python fixtures (including known deficiencies). Freeze existing valid calculations and handoff behavior as regression expectations.
- [ ] Obtain the maintainer's controlled EN 10025-2:2019 copy and relevant amendments; verify scope, Tables 6/7, clause 10.2.1, normative test-method edition and all applicable footnotes. Obtain ISO 6892-1 method references separately.
- [ ] Decide whether each extracted dataset may be redistributed in this repository and packaged releases. Do not commit proprietary standards documents, unauthorized table reproductions, actual laboratory reports or customer jobs. If redistribution is not authorized, commit schema/resolver/synthetic fixtures and provide a local import/build path for the licensed dataset.
- [ ] Establish independent technical review and versioning procedure: draft → reviewed → user-verified; record reviewer, date, controlled source version and findings. Structural validation or AI extraction alone is not technical verification.

**Gate:** exact source and redistribution decision documented; baseline fixtures and acceptance checklist available. Do not represent provisional scope as verified data.

### M1 — Normalized EN plate dataset and resolver (P0)

- [ ] Transcribe numeric requirements and rule applicability from controlled sources into the versioned schema; perform a second-person or independent source-to-record review, including units, interval edges, dashes, footnotes and product restrictions.
- [ ] Initial candidate scope: Table 6 S235JR/J0/J2, S275JR/J0/J2, S355JR/J0/J2/K2; Table 7 S185, E295, E335, E360 if plate-applicable. Target 14 designations / seven families subject to controlled-source verification. S460 and S500 long-product-only rows must not enter this plate library unless a different applicable product specification is explicitly added.
- [ ] Represent grade-specific allowed thickness up to 400 mm only where supported; preserve every independent band and open/closed endpoint, including thin-product rules below 3 mm, and gaps/unspecified properties. Do not extend a 250 mm band by extrapolation.
- [ ] Encode thin-product A80 and required nominal strip width where applicable, proportional gauge rules for other thicknesses, L/T sampling and conditional yield alternatives. A50 is not an A80 substitute. Verify the distinction between the product standard's normative test-method edition (reported as EN ISO 6892-1:2016; confirm against controlled copy) and a selected ISO 6892-1:2019 scenario.
- [ ] Build a pure resolver with schema and semantic validators; reject invalid numbers, duplicated IDs, ambiguous matches, overlapping/contradictory intervals, wrong product forms, missing provenance, inconsistent min/max pairs and incompatible test context. Unknown/no-match must remain unresolved.
- [ ] Refactor material lookup to consume the resolver while preserving the existing internal profile interface and calculation engine. Only label verified coverage that the loaded dataset actually provides.

**Gate:** source cross-check complete for released reference data; all boundary and applicability tests pass. If controlled sources or redistribution rights are missing, ship a generic library manager with synthetic examples or explicitly draft local imports, not a purportedly verified EN dataset.

### M2 — Material Library UX and custom persistence (P0)

- [ ] Add a dedicated Material Library view/tab with searchable grade, steel number, standard/edition and family; list profile origin, version and review status. Show coverage and applicable rules before activation.
- [ ] Keep free-text entry and known-grade convenience; exact matches show resolved properties, ambiguity requests explicit selection, unknown grades open custom configuration. Preserve active job until a staged profile is explicitly applied; warn before replacing scenario state.
- [ ] Add create, duplicate, edit, archive/remove custom profile; keep bundled source profiles read-only. Support simple context-specific profiles as well as reusable rule-based profiles. Do not silently shadow a bundled profile or overwrite another version.
- [ ] Generate canonical AI research prompt for one profile or a complete library, requiring plate-specific evidence, precise applicability, field-level source locators, null/missingness semantics and no fabricated values. Retain the V4.1 single-profile format with a validated conversion path that preserves its original context limits.
- [ ] Accept pasted or file-based JSON, schema + semantic validation, readable error paths, staged preview/diff, explicit apply, conflict/duplicate handling and atomic import. No scripts, HTML injection or external resource execution from imported content. Bound import size, record counts and strings.
- [ ] Save user libraries locally where browser storage is available; graceful handling of unavailable storage, quota, file-origin differences and corrupt data. Portable JSON export/import is the authoritative backup and transfer mechanism; user files remain local.
- [ ] Show source references and verification state near each comparison and in exports. Separate mathematical consistency, physical validity, reference comparison and optional plausibility screening. Never infer conformity from training alerts.

**Gate:** a new material can be added, saved, reopened and resolved without code changes; incompatible context and invalid imports cannot corrupt the active job. Desktop/mobile/keyboard and light/dark review complete.

### M3 — Reproducible job and QA contracts (P0)

- [ ] Introduce a versioned editable job successor (proposed `plate-tensile-job/2.0`) with library ID, dataset version/hash, profile/rule IDs, resolved limits and gauge/orientation/yield basis, source locators, verification state and original scenario context. Save the actual resolved reference snapshot, not just the lookup key.
- [ ] A saved V5 job must reproduce its original reference comparisons offline even if the material library is updated, removed or unavailable. A new reference evaluation requires explicit action, preview/diff and updated provenance; retain the original snapshot.
- [ ] Read existing `plate-tensile-job/1.0` and `plate-tensile-training-qa/1.0` jobs. V4.1 built-in jobs have no versioned reference snapshot; use a pinned legacy resolver where the original baseline is established, otherwise mark historical requirements unresolved and ask for explicit re-evaluation. Do not promise exact historical reproducibility for data never saved.
- [ ] Preserve original source-reported calculated expectations, fixed-cell evidence, specimen IDs, settings, active geometry/gauge modes, missing values and comparison tolerances. Validate v1/v2 and round-trip migrations; do not silently discard unrepresentable data on downgrade.
- [ ] Update `tools/job_exchange/` schema, template, prompt, README and synthetic examples consistently. QA JSON/Markdown should include library snapshot/provenance, active equations, reference comparisons and diagnostics; TSV remains a lightweight numeric table.
- [ ] Keep the existing Python Curve Studio handoff schema/version/status, fields, units, Fmax consistency and diagnostic checks. Update additive metadata only if regression-tested; avoid unnecessary changes to `studio/tensile.py`. Preserve maximum-load-only behavior.

**Gate:** old jobs open with explicit legacy provenance; new jobs reproduce their saved reference snapshot across a deliberate library change; handoff and evidence-retention regression tests pass.

### M4 — Packaging, tests and V5.0 release (P0)

- [ ] Build one self-contained HTML from the versioned inputs; fail builds when generated output is stale or data invalid; confirm no external runtime dependencies or network access required.
- [ ] Integrate discoverable tests with existing `python -m unittest discover -s tests -v`; add automated browser tests for solver and library workflows. Run existing source regression and `python standalone.py --self-test` on CI platforms.
- [ ] Verify Windows builder copies the HTML and required library/documentation assets; ensure no licensed private dataset or user-generated job leaks into public distribution or fixtures. Update build checksums, user guide and release validation per existing process.
- [ ] Run native Windows x64 build, frozen runtime tests, actual default-browser file opening on a clean target with no Python, JSON import/export, TUI handoff and portable directory tests (including paths with spaces). Record actual evidence; distinguish tests executed from planned/manual tests.
- [ ] Update README, integration guide, job-exchange docs, version identifiers and release notes. Review a dedicated implementation branch/PR; keep V4.1 release available for rollback.

**Gate:** all P0 milestones and regression gates pass, source review and redistribution status are explicit, native target acceptance recorded, and maintainer approves release. A calculator release does not approve material acceptance or a particular engineering calculation.

### M5 — Post-V5.0 expansion (P1; separate dataset releases)

Add plate profiles incrementally, only against applicable controlled editions: EN 10025-3/-4/-6, EN 10028-2/-3, ASTM A516/A516M, ASTM A36/A36M, ASTM A240/A240M, and corresponding test method configurations (e.g. ASTM E8/E8M). Each library must have its own applicability predicates, source review, test basis, version and tests. A333 pipe grades are out of scope. Do not transfer the EN orientation rule, 5.65 factor or elongation limits to ASTM automatically. More complex requirements not representable by the schema must be explicitly unresolved until the contract evolves. Consider a chronological audit trail only as a later feature; current QA exports are snapshots.

## 4. Acceptance test matrix

All tests below are planned, not executed by this roadmap.

| ID | Case | Required result |
|---|---|---|
| LIB-01 | Known grade + exact edition/condition; grade/steel-number alias | Same verified profile; no silent equivalence mapping |
| LIB-02 | Every published interval endpoint, just below/above; 3, 16, 40, 63, 80, 100, 150, 200, 250, 400 mm where relevant; width 600 mm boundary | Correct sourced rule or explicit no-match; no extrapolation |
| LIB-03 | Wrong product form, excluded long-product grade, unknown grade, ambiguous suffix, missing dimensions/condition | No guessed requirements; actionable custom/clarification path |
| LIB-04 | L/T and gauge mismatch, A50 vs A80, ReH vs conditional Rp0.2 vs ReL | Only compatible comparisons evaluated |
| LIB-05 | Duplicates, overlaps, gaps, bad units/numbers, min > max, missing evidence, malicious text | Validation rejects invalid data or exposes unsupported context; active job intact; text escaped |
| LIB-06 | Custom profile CRUD, persistence, import/export, duplicates, corrupt/denied storage | Portable round-trip, explicit collisions, safe recovery |
| JOB-01 | V4.1 saved job and legacy QA fixtures | Preserved inputs, expected values, evidence and explicit legacy provenance |
| JOB-02 | Save V5 job; alter or remove library; reopen | Original reference snapshot and solver results preserved; re-evaluation only on explicit request |
| JOB-03 | V5 editable job, QA JSON/Markdown, v1 profile import | Schema-conformant round trips; unchanged simulation labels; source locators and reference states retained |
| SOL-01 | Every equation direction; 1/20 specimens; over/under-constrained inputs; geometry; manual/proportional/fixed gauges | Fixed values unchanged; correct results/conflicts/hints; chart remains illustrative |
| XFER-01 | Current example handoff, valid and bad units, conflicting Fmax, unresolved inputs | Existing Python importer accepts valid transfer and rejects invalid; only maximum load transfers |
| UI-01 | Known/unknown lookup, ambiguous match, staged import, current job preservation, keyboard, mobile, dark/light | Clear status and accessible controls; no accidental loss of work |
| PKG-01 | Clean checkout → deterministic HTML build → offline browser; Windows package | No external runtime requests; reproducible asset and validation evidence; current launcher path works |
| QA-01 | Independent comparison against controlled source for all released requirement rules | No transcription/footnote discrepancy; review record and redistribution permission/status documented |

## 5. Decisions, risks and release evidence

| Decision / risk | Treatment |
|---|---|
| Source of truth | Controlled product specification, not AI output or an earlier draft transcription |
| Public repository rights | Do not publish restricted standards text or datasets without permission; local-import alternative is mandatory if rights are unclear |
| Legacy data | Preserve original reference if established; distinguish unknown historical state from new re-evaluation |
| Browser persistence | Convenience only; JSON backup is portable; no promise of storage persistence across file paths/browsers |
| Training plausibility | Optional teaching thresholds, not normative limits or evidence of fabrication |
| Change impact | Separate library version from app version; record source/version/hash in every new job; no silent reference upgrade |
| Implementation approach | `feature/material-library-v5` (proposed) with reviewable milestone commits and regression evidence; no direct replacement of working calculator |
| Open decisions | Controlled-copy availability and distribution rights; exact approved dataset scope; reviewer/maintainer acceptance; choice of browser-test harness |

Definition of done: an independently reviewed, legally distributable or locally importable reference library; deterministic lookup and safe custom material workflow; reproducible V5 jobs and explicit legacy migration; preserved solver/handoff; offline distribution and recorded release tests. The maintainer may defer M5 without blocking V5.0. No dates or delivery estimates are assigned without a project schedule.

## 6. Implementation entry point

Start with M0 and M1 schema/resolver fixtures before changing UI or jobs. Keep implementation status and linked PR/test evidence in this roadmap as work progresses. Do not check milestones merely because code was written; record the acceptance evidence and unresolved limitations.
