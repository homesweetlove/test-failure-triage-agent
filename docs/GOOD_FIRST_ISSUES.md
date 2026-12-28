# Good first issue candidates

These are suggestions for small PRs. Check for existing work first. Follow the [contribution guide](../CONTRIBUTING.md) and use synthetic inputs.

1. **Parametrized pytest IDs.** Add a case to `tests/test_parsers.py` with two bracketed parameter values. Assert that both full IDs survive in order.
2. **unittest setup errors.** Add a synthetic `ERROR: setUpClass` traceback. Check framework detection and preserve the class identifier without inventing a test method.
3. **Jest nested suites.** Test a three-level suite with a Unicode title and a source frame. Assert the full title and line number.
4. **Vitest paths.** Cover a nested TypeScript source path with a line and column. Check that the column is excluded from the filename.
5. **Go subtests.** Use a synthetic `--- FAIL: TestParse/empty` log and check that the slash-delimited name survives JSON rendering. No Go runtime is needed.
6. **Rust panic example.** Turn `examples/cargo_failure.log` into a short walkthrough in both READMEs. Show the extracted fields and explain the execution limit.
7. **Passing CLI output.** Add a subprocess test for `analyze --format json --out` on a passing pytest log. Assert exit 0 and a file decoding to null.
8. **HTML keyboard review.** Open `docs/report-demo.html` and operate the theme control with only the keyboard. Record the browser and check visible focus in both themes. Add focus styling if needed.
9. **Provider configuration errors.** Exercise a malformed `LLM_BASE_URL` via the CLI with a fake credential. Assert a nonzero exit and no credential in stderr.
10. **Benchmark glossary.** Add worked examples to the benchmark documentation showing why the synthetic eval results for rules and the scripted mock show 25/26 category matches and 23/25 file matches have different denominators. Keep generated results untouched.
