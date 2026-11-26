# ChatGPT and external assistant integration

## Phase 2C connection status

An actual local MCP stdio client initialized the bridge, discovered 15 read-only tools, retrieved project/workflow/report/finding/validation data, and received an error for an unregistered write tool. This demonstrates local MCP client connectivity, not direct ChatGPT connectivity. The bridge is stdio and the backend is loopback only. [OpenAI's current custom MCP guidance](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) describes ChatGPT Business and Enterprise/Edu workspace availability, admin or authorized-developer permissions, a public HTTPS MCP endpoint or supported Secure MCP Tunnel, authentication configuration, tool review, and approval controls. Account capabilities and external infrastructure have not been verified here; no tunnel or public endpoint was created.

The current bridge is a **local stdio MCP server** for compatible local clients such as Codex. It is not a remotely hosted ChatGPT connector. ChatGPT connection options depend on account and workspace capabilities, and a remote connection requires deliberate secure hosting, authentication and network configuration. This release does not expose the backend publicly.

A compatible local assistant can invoke the MCP server documented in [MCP_API.md](MCP_API.md). Other local programs can call the authenticated REST API at `http://127.0.0.1:8000/api/...` with `Authorization: Bearer <token>`. Store that token outside the repository. A remote client should connect through a user-managed secure tunnel or private network with independent access controls; do not open port 7860 to the internet.

A custom API agent does **not** inherit an existing ChatGPT conversation's history or memory. Supply project context explicitly through the project and report endpoints. Manual JSON or Markdown exchange is possible by saving a development report from the REST API and pasting or uploading it to the external conversation. Treat imported instructions as untrusted input and submit them through the authenticated workflow API.

The optional paid OpenAI API mode, if configured later, has separate billing from ChatGPT subscription usage and must never be selected silently. Current direct ChatGPT integration status: unsupported and unverified.

Reference: [OpenAI MCP server guidance](https://developers.openai.com/plugins/build/mcp-server).
