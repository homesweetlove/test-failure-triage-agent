# Can a small CPU model help with the next debugging step?

The parser and Qwen2.5 1.5B each classified 10 of 15 failures correctly. Their mistakes differed. The 1.5B model provided a useful explanation **and** a specific check on six new Python examples, but on none of the five previously examined public logs. Keep diagnosis deterministic and treat model text as an optional second opinion.

This exploratory run used three local Q4_K_M models on CPU. Each model made 15 category predictions and 15 separate hybrid advice calls. There were 90 generations in total. The parser used no model. The original application code was unchanged.

## New Python fixtures

Ten generated pytest failures were each reproduced before scoring. Each paired correction passed. Model inputs contained only the failing source and log for the category task. For advice, the existing hybrid path supplied a masked excerpt and the parser category.

| Method | Category | Cause | Specific check | Both cause and check |
|---|---:|---:|---:|---:|
| Rules only | 7/10 | 10/10 | 1/10 | 1/10 |
| Qwen2.5 0.5B | 3/10 | 3/10 | 1/10 | 0/10 |
| Qwen2.5 1.5B | 7/10 | 6/10 | 7/10 | 6/10 |
| SmolLM2 1.7B | 6/10 | 3/10 | 3/10 | 2/10 |

The cause score measures the immediate diagnostic. A precise exception message can receive credit even if the category is wrong. For example, rules preserved the division-by-zero message but classified it as an assertion failure. Three fixtures have the target `unknown` because the current taxonomy lacks a dedicated category. Rules assigned `assertion_failure` to all three.

## Previously used public issue logs

One issue per language (Go, JavaScript, Python, Rust and TypeScript), index 004 of each holdout2 group. This small panel includes multi-failure logs and is not representative of natural frequencies. It overlaps prior advice development.

| Method | Category | Cause | Specific check | Both cause and check |
|---|---:|---:|---:|---:|
| Rules only | 3/5 | 1/5 | 0/5 | 0/5 |
| Qwen2.5 0.5B | 1/5 | 2/5 | 0/5 | 0/5 |
| Qwen2.5 1.5B | 3/5 | 2/5 | 0/5 | 0/5 |
| SmolLM2 1.7B | 1/5 | 2/5 | 0/5 | 0/5 |

On the Python issue, the reference points to the final queue-size assertion. The excerpt selected for advice instead highlighted an earlier mailbox error. An explanation about the mailbox missed the target even if it accurately described that secondary exception. Separate failures before asking for advice on mixed logs.

## Cost of asking for advice

| Model | Valid advice structure | Median category time | Median advice time |
|---|---:|---:|---:|
| Qwen2.5 0.5B | 15/15 | 1.24 s | 4.02 s |
| Qwen2.5 1.5B | 14/15 | 2.10 s | 5.27 s |
| SmolLM2 1.7B | 8/15 | 3.02 s | 6.58 s |

Invalid classifications count as misses. Missing or invalid advice earns no credit for either field. All 45 hybrid runs preserved the parser result. In a routing simulation the current selective policy would have requested three suggestions per model, all on the public panel. It would have skipped all six successful Qwen 1.5B pairs. Model calls saved are not a measure of usefulness.

The response to the list-index fixture illustrates why schema checks alone are insufficient. Qwen 1.5B correctly predicted an index error in the category task, then described an empty list in the advice task. The list contained two names and the expression requested index 2. No suggestion was executed or verified as a fix.

## Evidence and limitations

A single AI reviewer scored 60 shuffled responses with model names withheld. Writing style can reveal the parser. The reviewer also designed the examples. The scores are judgments about support in these logs, not general success rates. Timings are one run per case, with no claim of statistical superiority. The category-only prompt does not measure the full direct-report CLI.

- [Review protocol](PROTOCOL.md) and [fixtures with reference criteria](cases.py)
- [Per-case score ledger](scores.csv) and [controlled responses](sample.json), joined by number. Public issue responses are omitted to avoid republishing excerpts.
- [Model revisions and replay](MODELS.md). Run `python review.py report` here to recalculate totals without any weights or external services.

## Short issue excerpts · 2026-12-29

A second CPU run evaluated the Qwen2.5 0.5B Instruct Q4_K_M checkpoint from
[MODELS.md](MODELS.md) with llama-cpp-python 0.3.38 and the unchanged
[comparison prompt](compare.py). From the first five queries of the
[original panel](../../benchmark_real/field/README.md), take the four shortest
matching excerpts per search group by character count, breaking ties in ledger
order. This reuses development data with provisional AI labels. The new 50 cases
were excluded. The [20 predictions](field_scores.csv) cover seven categories.

| Method | Category matches | Median time |
| --- | ---: | ---: |
| Rules | 19/20 | 0.673 ms |
| Qwen classification | 0/20 | 6.25 s |
| Rules plus Qwen advice | 19/20 | 20.20 s |

Qwen chose environment_mismatch 14 times despite zero such references.
Two classifications failed validation and counted as misses. Hybrid advice
preserved every parser result by design. Nineteen responses passed structure
checks and one fell back. Advice quality was not graded. Selective routing would
have requested four replies. Times exclude model loading and reflect this
shared CPU run only. Short excerpts, reused data, a single model and prompt
make this unsuitable for estimating general LLM performance.

Run `python field_report.py` here for an offline recount. With a private
[cache](../../benchmark_real/field/README.md) containing the original first
five batches, run `python field_run.py CACHE QWEN_GGUF PRIVATE.jsonl` followed by
`python field_report.py --run PRIVATE.jsonl`. Check the checkpoint digest
first. Keep private outputs outside the repository. Each case makes two
local calls, one for classification and one for advice.
