# Security

Bind the service to `127.0.0.1` and keep its bearer token private. Register only trusted local Git repositories. Approval is scoped to an exact workflow operation. Never permit automatic privileged hardware actions. Treat repository content and agent output as untrusted input. Back up the data directory with the service stopped. Do not expose the service to a public interface without a separately designed authenticated proxy and threat review.
