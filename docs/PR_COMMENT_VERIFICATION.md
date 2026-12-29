# Same-repository PR comments

On 2026-12-28 (KST), [draft PR #7](https://github.com/homesweetlove/test-failure-triage-agent/pull/7) exercised the composite Action on GitHub-hosted Ubuntu. Both runs used the same checkout of `cf058f72eb05e702841d95d5bed25ff09a924414`, the mock provider, and synthetic inputs.

| Run | Input | Result |
|---|---|---|
| [Create](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52183921358) | pytest | `tests/test_calc.py::test_add`, type mismatch |
| [Update](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52183962289) | cargo | `calc::tests::test_add`, assertion failure |

The GitHub API returned one bot comment after each run. [Comment 8132486701](https://github.com/homesweetlove/test-failure-triage-agent/pull/7#issuecomment-8132486701) kept the same ID while the report changed. The PR was closed without merging and the temporary workflow was removed. This covers sequential updates, not racing jobs or live model calls.

## Reproduce on a trusted branch

For a disposable test, use a dedicated draft PR in the same repository. Start with the bundled pytest log and change only the log input on the second push. Keep the pinned checkout and the author guard. Confirm the same bot comment changes in place, then close the PR without merging.

```yaml
name: Test comment lifecycle
on: pull_request
permissions: {}
concurrency:
  group: comment-check-${{ github.event.pull_request.number }}
  cancel-in-progress: false
jobs:
  comment:
    if: github.head_ref == 'test/comment-check' && github.event.pull_request.head.repo.full_name == github.repository && github.actor == github.repository_owner
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    permissions:
      contents: read
      pull-requests: write
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683
        with:
          ref: cf058f72eb05e702841d95d5bed25ff09a924414
          persist-credentials: false
      - uses: ./
        with:
          provider: mock
          test-log: examples/pytest_failure.log
          pr-comment: 'true'
```

This example assumes the repository is owned by an individual. Never run an untrusted PR checkout with write access. Keep comments opt-in. The default workflows retain read-only permissions.

On 2026-12-29 a [second smoke test](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52416505443) posted the [pytest report](https://github.com/homesweetlove/test-failure-triage-agent/pull/11#issuecomment-8169064655) from pinned commit 3d50552. PR #11 was closed without merging.
