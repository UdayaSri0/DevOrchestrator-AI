# Repository instructions

This project is local-first. Never modify a registered source repository during automated tests. Use disposable Git repositories and worktrees. Never print credentials, put secrets in source, use shell interpolation for user input, bypass Codex sandboxing, or perform GitHub write operations without explicit approval. Keep mock and real execution evidence distinct. Record real command exit codes and mark unexecuted checks as skipped.
