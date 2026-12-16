# Security Model

## Purpose

AI Control Bridge lets an explicitly configured MCP host send bounded keyboard and mouse input to the current desktop session. This is inherently powerful: a tool call can type, click, navigate, or alter the state of an open application.

## Assets to protect

- Integrity of the user's active desktop session.
- Predictable release of keys and mouse buttons.
- User control over when automation is allowed to act.
- Privacy of text entered through the bridge.
- Separation between input automation and unrelated local capabilities.

## Trust boundaries

1. **MCP host:** decides which tools the model can call and how user approval is handled.
2. **AI Control Bridge process:** validates tool arguments, owns input leases, and manages release lifecycles.
3. **Operating system:** accepts or rejects synthetic input through documented Windows APIs.

The MCP host is trusted to launch the configured local process. A compromised or misconfigured host can request any action exposed by the bridge.

## Threats and mitigations

| Threat | Mitigation |
|---|---|
| Accidental or malformed key names | Strict key allow-list |
| Unsupported mouse button | Left/right/middle allow-list |
| Excessively long hold | Configurable 0.1-30 second watchdog deadline |
| Overlapping operations release each other | Independent per-operation leases |
| Overlapping operations accidentally release unrelated leases | `release_lease` targets one opaque token; force release and stop are explicit global exceptions |
| Conflicting parallel mouse operations | At most one mouse action per parallel group |
| Invalid sequence partially executes | Validate every step before first side effect |
| Runaway sequence or parallel group | 25-step / 120-second sequence caps; 8-action parallel cap |
| Emergency stop races with later steps | Generation counter checked between actions and during waits |
| Release API fails once | Keep state tracked and retry with watchdog |
| Typed text accidentally appears in logs | Do not log text; RecordingBackend stores only character count |
| Unexpected text control sequences | Reject NUL and unsupported control characters; cap at 1,000 chars |
| MCP tool abuses local machine via shell | No shell, process, file, credential, or arbitrary-code tools |
| Remote network exposure | Local `stdio` is the only enabled transport |
| Development test moves real pointer | Recording backend and explicit dry-run mode |

## Residual risks

- The configured host can request unintended but valid input actions. Tokens identify input leases, not people or clients. A trusted host can force release all owners of a key/button or stop the session. Do not share this bridge among untrusted clients.
- The bridge avoids echoing malformed key names and unexpected fields. A host or SDK can still retain tool arguments or responses according to its own logging policy.
- `type_text` sends text to the currently focused application. A focus change can direct text to a different window; the bridge does not inspect screen contents or verify focus.
- The user should not send passwords, API keys, recovery codes, or other secrets through `type_text`.
- A process kill, OS crash, power loss, or desktop-session teardown can prevent watchdog cleanup.
- Windows may reject synthetic input to elevated applications, secure desktop, lock screens, remote sessions, or protected games. The bridge does not bypass those controls.
- A release API failure leaves the physical input state uncertain until a later retry succeeds.
- Multi-monitor coordinate bounds are modeled but mixed-DPI behavior has not yet been physically verified.

## Deployment guidance

- Do not run the bridge elevated unless a separately reviewed use case requires it.
- Keep the MCP server local and use the host's user-approval controls.
- Prefer tokenized `acquire_*` / `release_lease` tools when calls can overlap.
- Test with `RecordingBackend` first.
- Test real input only in a visible, harmless desktop session.
- Keep `emergency_stop` available to the host.
- Do not use it for unattended game automation or to bypass anti-cheat/access controls.
- Do not expose an HTTP transport without a separate authentication and threat-model review.

## 0.4 additions

The local latched pause blocks new actions after cancellation; release failures must be resolved before a local Python owner can resume. The standalone Control Lab always uses a simulation backend. It uses no physical key hooks. Plans reject text entry and duplicate JSON keys, limit input bytes and never overwrite existing files. Explicit key sequences and local files may still contain sensitive information; no automatic upload or collection is provided.
