# Public issue panel · 200 excerpts

The rules agreed with **171 of 200 provisional labels (85.5%)** before and after the patch.
Of 29 disagreements, 15 assigned an incorrect specific category and 14 returned
`unknown` for a specific reference. Of 48 references marked `unknown`, 34 matched.
These are category comparisons only. No LLM advice was scored and no issue code was executed.

| Search group | Baseline matches | Patched matches |
| --- | ---: | ---: |
| pytest | 35/40 | 35/40 |
| Go | 30/40 | 30/40 |
| Rust | 32/40 | 32/40 |
| JavaScript | 38/40 | 38/40 |
| TypeScript | 36/40 | 36/40 |

## Sampling and annotation

The baseline is `bcaa5de0940843741a7f5bbe18bbbca91c4aa0c9`. The candidate
parser was fixed before panel review (SHA-256 of triage_agent/parsers.py
`6d831874f4f27735c5de9d04c967398cded76847bda1825d312ea187c99fdecf`).
Both ran in auto mode on identical redacted inputs under Python 3.12.

[Queries](queries.json) record 15 GitHub issue searches, first page only, up to
100 results per query. [Extraction](panel.py) requires a test marker within
55 lines of a diagnostic. In query order we excluded previous repositories
(including metadata-only entries), repeated repositories and normalized
duplicates. From 632 candidates we sorted each group by SHA-256 of issue URL
and took 40 per group, skipping ambiguous or incomplete excerpts at one-based
ranks Go 9, Rust 26, JS 23, TS 3 and 18. Groups reflect search criteria.
They do not certify the language of each failure.

A single AI reviewer assigned provisional categories from brief diagnostic
snippets before comparing predictions. It had access to the taxonomy and parser.
Prefer the diagnostic nearest a test marker, treating comparison failures as
assertions, nil dereferences as null references and uncategorized exceptions
as unknown. Multi-error excerpts, truncated context, similar failures across
forks and query bias can distort agreement. There was no independent human
review. Flaky tests, resource exhaustion and environment mismatch have no
reference examples. Treat this as exploratory evidence.

## Replay from a source checkout

- `python benchmark_real/field/replay.py` recounts [stored predictions](cases.csv) offline.
- `python benchmark_real/field/replay.py --fetch` repeats public searches without credentials.
  It runs the current parser only on matching excerpt hashes and reports missing
  issues, drift and changed predictions. Search ranking, edits, rate limits and
  deletion can prevent complete reconstruction. Partial replay or changed
  predictions return nonzero.
- `python benchmark_real/field/replay.py --cache benchmark_real/.cache/field`
  reads private batches named after query IDs such as `00-py.json`, each with
  a query string and an items array of url/body objects. Keep raw data private.
  Replay of the collection snapshot matched 200/200 hashes and predictions.

Only links, extraction hashes, sampling metadata and labels are distributed.
The earlier 93 public excerpts improved from 80 to 81 matches. The 35 holdout2
excerpts stayed at 31. These three panels cover 328 cases with different
sampling and labeling methods. Only the earlier 128 excerpts ship in full.

## Follow-up on 2026-12-29

The follow-up compares commit `3d50552` against parser SHA-256
`cc5bb0051271f28065a481fb864ffbed1f90a8c2b1df3c11062d11bb392f8e76`.
Use `python benchmark_real/field/replay.py --panel reuse` or `--panel fresh`
with the same optional replay flags. Default cases.csv retains the historical run.

| Panel | Before | After | Incorrect specific categories before → after |
| --- | ---: | ---: | ---: |
| [Reused](reuse.csv) | 170/199 | 178/199 | 15 → 14 |
| [New repositories](fresh.csv) | 42/50 | 43/50 | 5 → 5 |

One previously correct Python issue (rank 7) changed hash and was excluded.
All 29 prior disagreements were recovered. Ten now agree (five Go, two Rust,
one each for Python, JS and TS), while two previously matching unknowns now
disagree. Both contain competing diagnostics. The 19 persistent disagreements
include weak labels, multiple failures and unsupported configuration messages.
The old 93 and 35 excerpts remained at 81 and 31 matches, respectively.

The parser was frozen before review of 50 additional excerpts. We repeated the
same queries and extraction, excluded the 200 repositories, sorted each group
by URL digest, skipped 12 candidates per group to avoid the earlier review
window, then used the next ten without filtering. The same AI reviewer assigned
provisional categories before scoring. Summary-only failures were included as
unknown. Go interface conversion was the single new match. At 86%, this fell
short of the 90% goal. Shared search methods, a small sample and single-reviewer
labels limit generalization. This panel should now be treated as exploratory.
