# Error analysis — 17 misclassifications (rules, 105 real cases)

This analysis covers the original rule-based run before the 2026-12-28
license audit. The current [results](RESULTS.md) and `results.json` cover
only the 93 retained logs. No real LLM benchmark was run.

The original run matched 48/53 dev labels (90.6%) and 40/52 held-out eval labels (76.9%)
for 88/105 correct overall (83.8%). All 17 errors were confident-wrong.
Only dev informed the earlier rule changes. This analysis made no further
changes. The proposed remedies need validation on new data.

Headline shape:

- **10/17 errors are `expected=unknown` → a specific category.** Of the 14
  cases labeled `unknown`, 10 were assigned a specific category; the parser
  predicted `unknown` only 4 times in 105 cases. Abstention is nearly absent.
- The other 7 are specific → specific: `assertion_failure -> compilation_error`
  ×3, and one each of `compilation_error -> flaky_test`,
  `compilation_error -> dependency_error`, `resource_exhaustion -> timeout`,
  `timeout -> assertion_failure`.
- By language: TypeScript 6, Rust 5, JavaScript 3, Python 2, Go 1.
  By split: eval 12, dev 5 (dev informed the rules, per README).

## Root-cause types (one primary type per case; counts sum to 17)

| Type | Count | Meaning |
|---|---:|---|
| A. Label ambiguity / unknown-label artifact | 7 | The predicted category is semantically defensible — arguably correct — but ground truth says `unknown` (6) or the other side of a known boundary (1). The label follows a generic primary line (`FAIL …`, `--- FAIL: …`, a panic header whose message is on the next line) while the excerpt body contains a clear diagnostic. |
| B. Taxonomy gap + overconfidence on a secondary/incidental signature | 4 | Expected `unknown` and the prediction is *not* defensible as the primary failure: the real diagnostic has no category (arithmetic overflow, PDF parse error, request-too-large, WASM alloc failure), so a secondary or incidental signature in the excerpt wins instead of abstaining. |
| C. Multi-error log — competing signatures, primary-selection failure | 6 | The excerpt contains two or more real failures of different categories (two commands, nested suite output, summary lists); label and parser pick different ones. |

Cross-cutting tags (non-exclusive): multi-error/competing signatures are
present in 10/17 excerpts; truncated/nested/garbled excerpt text in 3
(`real-rs-012` nested suite output with `error[E0001]: no` cut off,
`real-rs-006` interleaved thread output, `real-ts-007` ellipsized paths);
keyword collision with non-diagnostic text in 3 (`assert!` in repro code in
`real-rs-001`, "flaky-test:" prose in `real-rs-012`, `"timeout":true` JSON
field in `real-ts-003`); framework-specific formats in 4 (Rust panic-message
placement, Jest `Expected:/Received:` without `expect(`, `expect.assertions`
bookkeeping, mixed Lua+Go output).

## Per-case table

| Case | Lang/split | Expected → predicted | Type | Evidence in excerpt |
|---|---|---|---|---|
| real-go-018 | go/dev | unknown → null_reference | A | Six failing subtests; excerpt repeatedly shows `invalid memory address or nil pointer dereference` and "returned a Go nil". Label primary is the generic `--- FAIL:` line. Also multi-error (Lua plugin output + Go tests). |
| real-js-007 | js/eval | unknown → dependency_error | A | Three `Cannot find module './my%20file.js'` rejections are the whole failure; label primary is generic `FAIL ./a.test.js`. (Dependency vs import is itself a boundary, but `unknown` understates a clear module-resolution failure.) |
| real-js-010 | js/eval | unknown → dependency_error | A | 14 suites fail to run with `ERR_MODULE_NOT_FOUND: Cannot find module …decimal128.mjs`; label primary is generic `FAIL tests/rational.test.js`. |
| real-js-011 | js/eval | unknown → assertion_failure | B | Primary failure is `wasm allocation failed` (arguably resource_exhaustion, labeled unknown); the secondary Jest bookkeeping error `expect.assertions(2) … received zero assertion calls` supplies the assertion signature. |
| real-py-001 | py/eval | unknown → null_reference | B | Chained exceptions: `RequestContentTooLarge`, then `AttributeError: 'NoneType' object has no attribute 'error'` while handling it, then `RuntimeError: content already consumed` (the labeled primary). The middle, secondary NoneType signature wins. |
| real-py-021 | py/dev | unknown → type_mismatch | B | Multiple tracebacks; labeled primary `ValueError: Could not read info dict from PDF` has no category, an earlier secondary `TypeError: 'TypeError' object cannot be interpreted as an integer` supplies the type signature. |
| real-rs-001 | rs/dev | unknown → assertion_failure | B | Panic is `attempt to subtract/multiply with overflow` — arithmetic overflow has no category. The only assertion text is `assert!(…)` in the repro test code pasted above the output (keyword collision), plus generic `FAILED`. |
| real-rs-006 | rs/eval | unknown → index_error | A | `Vector::index: index out of bounds: 0 < 0` repeated in garbled, interleaved thread output; label primary is the mangled panic header line, which carries no message. |
| real-rs-007 | rs/eval | unknown → index_error | A | Panic message on the line after the header: `index out of bounds: the len is 1 but the index is 1`. Label primary is the header only. |
| real-rs-012 | rs/eval | compilation_error → flaky_test | C | Nested log: an outer assertion failure quoting an inner suite run containing truncated `error[E0001]: no`, plus CI-gate prose ("flaky-test: …", "add the label known-flake"). Label follows the inner compile diagnostic; parser follows the flaky prose. Truncated + nested excerpt. |
| real-rs-013 | rs/dev | assertion_failure → compilation_error | C | Excerpt opens with a linker failure (`collect2: error: ld returned 1`, `could not compile pica-ui`) and then lists several `assertion left == right failed` test failures. Two real failures; label picks the assertions, parser the compile error. |
| real-ts-001 | ts/eval | assertion_failure → compilation_error | C | Issue pastes two commands: Vitest assertion failures and a separate `npm run typecheck` `error TS2304`. Label follows the assertions, parser the TS diagnostic. |
| real-ts-002 | ts/eval | assertion_failure → compilation_error | C | Same pattern: Vitest `AssertionError: expected 4 to be 3` plus typecheck `error TS2769/TS7006` lines from a second command. |
| real-ts-003 | ts/eval | resource_exhaustion → timeout | C | Primary is OOM (`Zone Allocation failed - process out of memory`, workers SIGTERM-killed), but a child-process error in the same excerpt carries `"timeout":true,"elapsed":15051`. Competing signatures; keyword collision on the JSON field. |
| real-ts-007 | ts/eval | compilation_error → dependency_error | A | `error TS2307: Cannot find module './fixtures/greenhouse.json'` — the known TS2307 boundary: `labels.json` overrides a near-identical case to dependency_error ("module resolution failure, not a type error"), while this case is labeled compilation_error. Either label is defensible; they are inconsistent with each other. |
| real-ts-011 | ts/eval | timeout → assertion_failure | C | Many repeated `expect(received).toBe(expected)` 404 failures and `expect(locator).toBeVisible() failed` lines, ending in a single `Test timeout of 30000ms exceeded.` Label follows the last/primary timeout; parser follows the dominant assertion signature. |
| real-ts-015 | ts/dev | unknown → assertion_failure | A | `Expected: "5.0.0" / Received: "5.0.0-beta.2"` is a plain assertion mismatch, but with no `expect(` in the output (it appears only in the suggested-fix code below); label primary is generic `FAIL …spec.ts`. |

## Reading the three types

- **Type A (7) is mostly a labeling artifact, not parser error.** In 4 cases
  the recorded primary error is a generic `FAIL`/`--- FAIL:` line and in 2 a
  Rust panic header whose message sits on the next line, so the
  primary-diagnostic labeling procedure returned `unknown` while the excerpt
  body contains an unambiguous diagnostic that the parser (reading the whole
  excerpt) correctly names. `real-ts-007` shows the same procedure labeling
  TS2307 both ways across cases. Consequence: the 83.8% headline
  *understates* parser quality on these, and "unknown recall" on this set
  partly measures label-procedure artifacts. Any future set should label
  from the excerpt body, not only the primary line (holdout2 below did this
  in manual review and had to override 5 such proposals).
- **Type B (4) is the genuine overconfidence failure.** When the primary
  diagnostic has no category, the parser still emits a specific category
  from whatever secondary signature is present (chained-exception middle
  frames, Jest assertion-count bookkeeping, `assert!` in pasted repro code).
  These are the operationally harmful confident-wrong cases: the named
  category points at a non-primary error.
- **Type C (6) is a task-definition question.** Real issue excerpts often
  contain several failures (two commands pasted together, summary lists,
  nested suite output). A single-label scheme forces a primary-selection
  convention (first? last? dominant? the one the issue is about?) that the
  label procedure and the parser apply differently. Multi-label output or
  an explicit primary-selection convention would be needed before these
  count cleanly as errors.

Hypotheses for future work (to validate on new data, not tuned here):
abstention when only weak/secondary signatures match; distinguishing
diagnostic lines from pasted code/prose; and a stated primary-selection
convention for multi-error excerpts. The independent holdout2 set below
exercises the current, unchanged rules.

## Holdout2 — independent set, current rules untuned

`holdout2/` contains 35 new real cases (7 each Python/JavaScript/TypeScript/
Rust/Go) from public GitHub issues created 2019–2021, with **zero repo or
issue-URL overlap** with the 105 above, permissive licenses only
(MIT 20, Apache-2.0 8, BSD-3-Clause 6, BSD-2-Clause 1; SPDX + evidence per
case), manual label review, and redaction checks. Full provenance, coverage
and limits: `holdout2/README.md`; raw output: `holdout2/results.json`.

| Slice | N | Accuracy | Confident-wrong | Unknown |
|---|---:|---:|---:|---:|
| overall | 35 | 88.6% (31/35) | 11.4% (4/35) | 5.7% |
| python | 7 | 85.7% | 14.3% | 14.3% |
| javascript | 7 | 85.7% | 14.3% | 0.0% |
| typescript | 7 | 85.7% | 14.3% | 0.0% |
| rust | 7 | 100.0% | 0.0% | 0.0% |
| go | 7 | 85.7% | 14.3% | 14.3% |

The 4 errors repeat the patterns above, which is the useful signal:
`unknown -> assertion_failure` ×2 (`holdout2-js-006` thrown-string failure
with `expect(…)` only in pasted test code; `holdout2-ts-003`
`ReferenceError: nameof is not defined` with `expect(true)` in the snippet —
both keyword collisions of type B), `assertion_failure -> null_reference`
×1 (`holdout2-py-004`, a multi-failure summary list whose secondary lines
include a `'NoneType' object is not subscriptable` — type C), and
`flaky_test -> timeout` ×1 (`holdout2-go-004`, flaky-by-timeout boundary,
type A/C). No type-A label-artifact errors occurred, because manual review
overrode the generic-FAIL proposals before evaluation.

Caveats before comparing 88.6% (holdout2) with 83.8% (original): different
era (2019–2021 vs 2022–2026 framework output), different category mix
(unknown 4/35 vs 14/105; no resource_exhaustion/configuration_error/
environment_mismatch in holdout2), and holdout2 labels received the
body-aware manual review whose absence caused most type-A errors above.
The comparison supports "no large regression on independent data", not a
precise improvement estimate.
