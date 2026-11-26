# Workflows

The intended workflow is goal → plan → scoped approval → isolated implementation → diff review → validation → repair when necessary → evidence report. Every transition and actual command result must be persisted. The repair loop has a default maximum of five iterations and stops on repeated failures, critical security findings, missing authentication, cancellation or an approval gate. A process interrupted during external execution must be treated as uncertain after restart.
