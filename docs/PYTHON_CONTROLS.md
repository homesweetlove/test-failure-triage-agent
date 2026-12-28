# Passing and failing Python controls

The public issue benchmark contains failures only. These checks also ask whether the analyzer raises an alarm for a successful run.

Each of five tiny unittest scenarios runs under pytest and unittest with five sets of output options. Each run has a paired failing version with a single incorrect assertion. Scenarios cover ordinary output, expected exceptions, warnings, handled exceptions printed to stdout and timeout-related text on stderr. The runner checks the subprocess exit code and summary before scoring. A report on a passing run counts as a false positive. A missing report on a failing run counts as a false negative.

| Local run | False positives | False negatives |
|---|---:|---:|
| Before, cf058f7 | 6/50 | 0/50 |
| After the parser change | 0/50 | 0/50 |

Five false positives came from a handled ValueError printed during a successful run. One verbose unittest warning was misclassified because Go detection matched across a newline after a lowercase ok. [Paired results](python-controls.csv) were collected on Linux with Python 3.12.16 and pytest 9.2.0.

These are generated regression controls reused during development. The variations are related and do not estimate real-world false-positive rates. They do not evaluate model advice. Replaying the separate 93 public failures and 35 holdout failures still detected all 128 and yielded 80/93 and 31/35 exact category matches.

To reproduce in a source checkout with pytest installed, run the following command with a fresh output path.

```bash
python scripts/check_controls.py --out local-results.json
```

This runs only the bundled generated code in temporary directories, requires no credentials and returns nonzero for any detection error.
