# Threat model

Assets: registered repositories, local credentials, task history, process permissions and GitHub account access. Boundaries: browser to API, MCP client to bridge, repository text to agent prompt, agent output to orchestration decisions, and process to host. Repository content and model output are untrusted.

Controls: localhost binding, bearer authentication, explicit project registration, canonical paths, argument-array subprocesses, bounded/redacted output, process group termination, timeouts, approval scopes and no automatic GitHub writes. Repository validation runs with Bubblewrap filesystem and network isolation; its worktree is read-only and unrelated home files are hidden. Isolation setup failure stops execution. Codex's own sandbox is selected by role; an independent outer isolation audit is still needed. No privileged hardware test is allowed automatically.
