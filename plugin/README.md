# Symphony Azure Plugin

This plugin provides **Agent Skills** and an **MCP server** for Azure management. Any compatible agent runtime (GitHub Copilot, Cursor, Claude Code, Symphony) can load the skills and call the MCP tools.

## Layout (same as [GitHub Copilot for Azure](https://github.com/microsoft/github-copilot-for-azure))

- **`.mcp.json`** – MCP server registry; point `url` to your MCP server (e.g. `http://localhost:8000` or your deployed URL).
- **`skills/`** – One folder per skill:
  - `SKILL.md` – Purpose, capabilities, assumptions, safety, example prompts, script usage.
  - `examples/` – Bicep, Terraform, or `az` CLI examples.
  - `scripts/` – Helper scripts referenced by the skill.

## Skills

| Skill | Purpose |
|-------|--------|
| **azure-infra-management** | Resource groups, resources, subscriptions; list/show; create/update/delete RG; deploy Bicep/Terraform (with dry-run). |
| **azure-finops** | Cost by tag, cost queries, budget and export patterns. |
| **azure-governance-security** | Policy assignments, compliance; list policies; apply policies (with dry-run). |

## Registering the MCP server

### Cursor

1. Open Cursor Settings → Features → MCP.
2. Add a server. For HTTP:
   - **URL**: `http://localhost:8000` (or your MCP server URL).
   - Or use the snippet from `.mcp.json` in your Cursor MCP config file.

### GitHub Copilot

1. Repo **Settings → Copilot → Coding agent → MCP Configuration**.
2. Paste the contents of `.mcp.json`, or add under `mcpServers`:
   ```json
   "symphony-azure": {
     "type": "http",
     "url": "https://your-mcp-server.example.com"
   }
   ```

### Claude (Claude Code / API)

Configure your MCP client to use HTTP transport and the same URL as above.

## Safe-by-default

- Prefer **read-only** tools unless the user explicitly asks for changes.
- Mutating tools support **`dry_run`**; when `true`, no changes are applied.
- See each skill’s SKILL.md for safety constraints and example prompts.
