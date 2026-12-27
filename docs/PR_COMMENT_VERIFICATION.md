# PR comment verification

Status: **not yet verified in a live GitHub Actions run** (as of 2026-12-28).
The comment logic in `scripts/action_entrypoint.py` is covered by local
fake-runner tests (`tests/test_action_entrypoint.py`, marker-based dedupe,
fork refusal), but no live run has posted a comment yet.

## Why it could not be verified from Muse

Adding or modifying a file under `.github/workflows/` requires the
`workflows` permission on the token pushing the change. The Muse GitHub
App installation used for this repository does not have that permission:
pushing `.github/workflows/self-test.yml` failed with
`403 Resource not accessible by integration` (git tree creation), and the
existing workflows (`tests.yml`, `self-test.yml`) run with
`permissions: contents: read` and never set `pr-comment: 'true'`, so no
existing run exercises the comment path.

## What is needed to verify it live

Either of these, by the repository owner:

1. Grant the Muse GitHub App the **Workflows: Read and write** permission
   (GitHub → Settings → Applications → Muse → Repository permissions →
   Workflows), approve the permission change, then ask Muse to push the
   workflow below; or
2. Add the workflow file below yourself via the GitHub web UI or a local
   clone on a test branch, open a same-repository PR, and check that one
   comment with the `<!-- test-failure-triage-agent -->` marker appears and
   is updated (not duplicated) on a second push.

The workflow itself needs `permissions: contents: read` plus
`pull-requests: write` (only for the comment job). Fork PRs are refused by
the entrypoint and must not receive secrets.

```yaml
name: PR comment check
on: [pull_request]
permissions:
  contents: read
  pull-requests: write
jobs:
  triage:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4
        with:
          persist-credentials: false
      - uses: ./
        with:
          provider: mock
          test-log: examples/pytest_failure.log
          pr-comment: 'true'
```

Expected: exactly one PR comment starting with the marker; pushing again
updates the same comment. Delete the test workflow/PR afterwards.
