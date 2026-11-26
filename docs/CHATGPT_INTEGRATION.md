# ChatGPT and external assistant integration

The current bridge is a **local stdio MCP server** for compatible local clients such as Codex. It is not a remotely hosted ChatGPT connector. ChatGPT connection options depend on account and workspace capabilities, and a remote connection requires deliberate secure hosting, authentication and network configuration. This release does not expose the backend publicly.

A compatible local assistant can invoke the MCP server documented in [MCP_API.md](MCP_API.md). Other local programs can call the authenticated REST API at `http://127.0.0.1:7860/api/...` with `Authorization: Bearer <token>`. Store that token outside the repository. A remote client should connect through a user-managed secure tunnel or private network with independent access controls; do not open port 7860 to the internet.

A custom API agent does **not** inherit an existing ChatGPT conversation's history or memory. Supply project context explicitly through the project and report endpoints. Manual JSON or Markdown exchange is possible by saving a development report from the REST API and pasting or uploading it to the external conversation. Treat imported instructions as untrusted input and submit them through the authenticated workflow API.

The optional paid OpenAI API mode, if configured later, has separate billing from ChatGPT subscription usage and must never be selected silently. Current direct ChatGPT integration status: unsupported and unverified.

Reference: [OpenAI MCP server guidance](https://developers.openai.com/plugins/build/mcp-server).
