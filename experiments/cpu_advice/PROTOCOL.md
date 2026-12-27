# CPU pilot protocol

This is a small engineering comparison, not a model ranking. Freeze the application at commit `042dc4caea5b930434545c0efe14599f9795c5a3`. No provider credentials, hosted inference or GPU are required.

## Data

- Primary panel: ten new, deliberately broken Python fixtures and ten corrected controls. Execute each in its own temporary directory. Check for a nonzero pytest assertion or exception outcome on the broken side and an explicit pass on the corrected side. Prepend the failing source to the short pytest traceback and replace run durations. The corrections are examples to validate the fixtures, not model-generated patches. Do not score corrected logs as failures.
- Secondary panel: use item 004 in each language from the public holdout2 snapshot. These issue logs have already been used to develop the advice path. Do not treat them as independent confirmation. For classification use the existing issue labels even when several errors are present.
- Use one log per request. No model sees the expected label, reference correction or rubric. All three models use matching input hashes within each task. The two tasks use different prompts and contexts.

## Tasks

1. Predict one of the 13 categories. Compare the unmodified rule parser with a short category-only prompt per model on the entire masked log. The category prompt is an experiment, not the CLI's full direct-report schema. Invalid predictions are incorrect. KeyError, ZeroDivisionError and invalid integer literals have no specific category here, so the controlled target is unknown.
2. Generate optional advice using the production hybrid path. Each model receives the rule category and a masked diagnostic excerpt. The software constructs the citation and cannot accept a model change to the verdict. Check equality of every parser result before and after advice. Project selective routing by reusing the same responses only on low-confidence or unknown inputs. Do not count a skipped call as a correct suggestion.

## Review

Shuffle the rules-only text and three model outputs, withholding model names, category predictions, timing and order from the reviewer. Use a single AI reviewer and the same case-specific reference from cases.py for all four methods. Writing style may reveal the rules and the reviewer has seen the cases. The scores are exploratory.

- Cause (0 or 1): identifies the specific failure mechanism or mismatch supported by the log, without a material contradiction. A category name, speculative unrelated cause or generic hint earns zero. An exact diagnostic may count if it captures the relevant cause. Judge only the explanation field.
- Check (0 or 1): points to a particular relevant value, index, import, configuration or condition and gives a sensible inspection or correction. A generic request to inspect logs, an invented dependency or changing a correct test solely to make it pass earns zero. Judge only the next-step field.
- Both: the same answer must earn both points. A fallback earns two zeroes for model advice even though the parser report remains available. A valid JSON response alone earns no points.
- Review the issue panel against the reference diagnostic, not an unrelated secondary traceback. A recommendation is not a verified fix. Report raw numerators and denominators separately by panel.

## Measurement

CPU only, four inference threads and five batch threads, context 4096, seed 42, temperature zero, llama.cpp JSON mode, 40 generated tokens for category and 160 for advice. Process each model sequentially in the same order, one trial per input, no retries. Record single-call elapsed times and provider token counts. Exclude model loading, fixture generation and rating. Include schema validation and the parser in hybrid time. Prompt caching, shared CPU scheduling and lack of repeats preclude precise speed comparisons.
