# Roadmap

## Next milestone after Phase 2D

Build and verify a Codex client/agent command separation that preserves supported ChatGPT authentication without exposing credential storage or unrelated host files to generated commands. Evaluate a working native permission profile or a brokered client with an outer rootless sandbox. Validate private `/tmp`, no unauthorized reads/writes/network, symlink and traversal resistance, cancellation cleanup, approvals, and source Git metadata protection through the production path. Only then enable real execution and run one fresh disposable workflow. Direct ChatGPT connectivity remains separate future work.

1. **Phase 2 core:** lifecycle management, isolated validation, real Codex planner/developer/reviewer, durable events and usage-limit recovery. Implemented with the verification limits in `IMPLEMENTATION_STATUS.md`.
2. **Next:** fresh live two-step repair demonstration; independent security auditor; external isolation audit for Codex; stronger secret storage and cancellation tests against live processes.
3. **After core verification:** full agent configuration, GitHub issue/PR/CI integration, optional paid API orchestration, and secure remote MCP connectivity.
4. **Release hardening:** broader negative tests, dependency review, migration backup/restore drill, packaging, and release checklist.
