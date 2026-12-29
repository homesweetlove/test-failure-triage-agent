# Security policy

## Report privately

For suspected secret exposure, unsafe execution or a trust boundary failure, use **Security → Report a vulnerability** on the repository if available. If the option is absent, request a private contact route from a maintainer without disclosing details publicly. No dedicated security mailbox or response time is advertised here.

Include the affected commit, platform, execution mode, impact and minimal synthetic reproduction. Remove credentials, real logs, private paths, traces and source. If a credential was exposed, revoke or rotate it promptly and restrict access to affected reports and artifacts.

## Execution boundaries

- Prefer `analyze --provider mock` for untrusted logs. The Action analyzes text only. Other workflow steps such as installing dependencies or running tests can still execute checkout code.
- Use read-only contents permission and disable persisted checkout credentials. Keep fork PRs free of secrets and write tokens. Avoid running untrusted checkout code in privileged workflows. Pin actions to reviewed full commit SHAs.
- Commenting requires an explicit opt-in, GitHub CLI and PR write access. The Action skips fork PR comments. Grant write access only in trusted contexts.
- Treat instructions, links, paths and diffs from logs or models as untrusted. Review suggestions manually. Never pipe analysis output into a shell.
- The traced agent can read source. `--demo` and `--trusted-local` enable unsandboxed execution with the caller's privileges. Use a disposable environment with restricted network access, no secrets and no sensitive mounts. Temporary copies protect against ordinary patch writes only. Use `--bwrap` explicitly for Linux namespace isolation. It mounts system tools and Python prefixes read-only, including any sensitive files in those locations. The copied project remains writable. Use a clean runtime and trusted projects. This does not cap CPU, memory or disk usage or defend against a malicious test forging results.
- Default verification limits are three files, 200 added plus removed lines, three attempts and 120 seconds per pytest process. Static patch checks and subprocess limits cannot establish code safety.

## Data handling

Masking can miss secrets. Sanitize inputs before analysis. Review reports, job summaries, PR comments, JSONL captures and uploaded artifacts for sensitive data. Bound retention and restrict readers. Historical synthetic captures include full messages.

External model calls require explicit consent (`TRIAGE_ALLOW_EXTERNAL=1` for CLI and Action). Confirm endpoint ownership and data handling, including for local servers that may forward requests. Prompts may include logs and, in agent mode, source excerpts. Leave `SENTRY_DSN` unset to keep agent traces local. Sentry forwarding is independent of provider consent.
