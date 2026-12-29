# GitHub Marketplace preparation

**Unpublished.** The GitHub release and Marketplace listing are separate. This checklist records future work and does not authorize publication.

- [ ] Confirm repository eligibility, listing name availability, maintainer access and current Marketplace requirements.
- [ ] Review [action.yml](../action.yml) inputs, defaults, outputs, description and optional branding against the README examples.
- [ ] Review pinned dependencies and inspect the composite entrypoint for token handling, log masking and outbound requests.
- [ ] Run the [self-test](../.github/workflows/self-test.yml) on GitHub with synthetic data. Separately run the example workflow with a failing test. Confirm the job stays failed and reports show `verified=false`.
- [ ] Check all report formats, missing logs, timeout behavior and temporary paths on a hosted runner.
- [ ] Exercise comment creation and updates on a trusted same-repository PR. Confirm fork PRs receive no secrets or write access and skip comments.
- [ ] Review the Apache-2.0 license, security reporting route, changelog and bilingual examples. Document any remaining unverified behavior.
- [ ] Obtain release approval, select a reviewed commit and prepare release notes and a version tag. Keep SHA pinning guidance.
- [ ] After authorized publication, verify the public listing and run the documented example against the published commit before changing status claims.
