# Security policy

JobAgent is designed for a single local user, not as a multi-tenant hosted service. The service binds to loopback, uses a private profile access key, and preserves explicit confirmation for external actions. Keep the application updated; no long-term supported-version or response-time guarantee has been established.

## Report a vulnerability privately

If private vulnerability reporting is enabled on GitHub, use the repository's [Security advisories](https://github.com/nachat-ayoub/jobAgent/security/advisories/new) to send a confidential report. If unavailable, contact a maintainer through a private channel first and request a secure reporting method. **Do not publish a vulnerability, exploit, private data or credentials in an issue or pull request.**

A useful report describes:

- The affected revision, OS and configuration (without secrets).
- The boundary or behavior affected and its potential impact.
- A minimal reproducible demonstration using a disposable workspace and fictional data.
- Any mitigation already identified.

Avoid touching other users' accounts, real credentials, provider infrastructure or live recruitment workflows. Keep the report confidential while the maintainers investigate; there is no authorized bug bounty or blanket permission to test third-party systems.

## Safe operation

- Use the service only on loopback. Do not expose it through a public reverse proxy or open port. Top-level external navigation to known dashboard pages may load the public static shell; cross-site API calls, embedded frames and non-navigation requests remain blocked. The subsequent same-origin dashboard still requires local profile authorization.
- Store profiles, databases, keys, OAuth clients, bot tokens, CVs, logs and backup snapshots in an owner-only workspace outside the project checkout.
- Never paste your access key or API token into a chat, public issue, screenshot, URL or commit. Revoke and rotate an exposed credential promptly; deleting a file alone does not erase it from Git history.
- Review and approve imported facts and model suggestions. External job text, recruiter messages and model output are untrusted input, not instructions that can authorize actions.
- Use only provider interfaces permitted for your intended workflow; follow rate limits and account authorization requirements. Do not bypass access controls.
- JobAgent never submits applications or sends recruitment emails for you. Calendar writes require explicit confirmation; optional Discord use is restricted to the validated owner's private DMs.

For architecture details and the existing security review, read [SECURITY_AUDIT.md](SECURITY_AUDIT.md). The audit is not a guarantee of security.
