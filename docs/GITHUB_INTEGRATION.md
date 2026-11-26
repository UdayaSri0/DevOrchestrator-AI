# GitHub integration

GitHub CLI is installed and authenticated on the development host. The application does not yet fetch issues, PRs or CI state, and it does not perform GitHub write operations. A future adapter should use the user's existing `gh` authentication with least privilege, prepare draft PR details from actual reports, and require scoped approval before creation. Push, merge, release and protected-branch operations remain manual.
