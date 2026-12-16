# Security Policy

## Scope

AI Control Bridge sends synthetic keyboard and mouse input to the local interactive desktop. A connected AI client may therefore cause real actions in the user's active applications.

See [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md) for the fuller threat model and residual risks.

## Safety design

- The default MCP transport is local `stdio`; the project does not open a listening network port.
- No shell, PowerShell, arbitrary process execution, file deletion, or credential-reading tools are exposed.
- Held keys and mouse buttons have a watchdog timeout.
- `emergency_stop` invalidates persistent lease tokens and releases every tracked key and mouse button.
- Token-scoped leases prevent one caller from releasing another caller's input by accident.
- Parallel groups and sequences have strict action, duration, and concurrency limits.
- Unicode text entry is bounded; typed contents are not logged or retained by the recording backend.
- Text is sent to the currently focused application, so callers must not send passwords or secrets.

## Reporting a vulnerability

Please do not publish exploit details in a public issue. Contact the repository maintainers privately using GitHub's security advisory feature. Include the affected version, reproduction steps, and impact.

## Responsible use

Only control devices and applications you own or are authorized to operate. Do not use this project to bypass anti-cheat, access controls, security prompts, or another person's consent.
