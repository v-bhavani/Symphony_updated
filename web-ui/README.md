# Symphony Azure Agent – Web UI

Minimal production-ready web UI to test the Azure agent: chat interface, config panel (GPT API key, MCP server URL, dry-run), and API route that calls GPT with MCP tools and returns messages plus tool traces.

## Stack

- **Next.js 14** (TypeScript), **Tailwind CSS**
- **OpenAI** (or Azure OpenAI) for the LLM; **MCP** for Azure tools

## Run locally

```bash
cd web-ui
cp .env.example .env.local
# Edit .env.local: OPENAI_API_KEY, NEXT_PUBLIC_MCP_SERVER_URL (optional, default http://localhost:8000)
npm install
npm run dev
```

Open http://localhost:3000. Enter your GPT API key and MCP server URL in the config panel if not using env.

## Point at another MCP server

- Set **MCP server URL** in the config panel (e.g. `http://your-mcp-host:8000`), or
- Set `NEXT_PUBLIC_MCP_SERVER_URL` in `.env.local` and rebuild. The API route uses `MCP_SERVER_URL` (server-side) and the request body can override with `mcpServerUrl`.

## Add a new skill/tool and expose it in the system prompt

1. **MCP server**: Implement the tool in `mcp-server/tools/` and register it in `mcp-server/main.py` (`TOOLS` array and `HANDLERS` dict).
2. **System prompt**: Edit `web-ui/lib/system-prompt.ts` and add the new tool’s name, description, and parameters to the “Available tools” section so the model knows when and how to call it.
3. **Dry-run**: If the tool is mutating, add its name to the `dryRun` check in `app/api/chat/route.ts` so that when the UI is in dry-run mode, the backend passes `dry_run: true` to that tool.

## Docker

From repo root:

```bash
docker-compose up web-ui
```

The compose file runs the MCP server and web UI; the UI talks to the MCP server at `http://mcp-server:8000` inside the network.

## Env (see `.env.example`)

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | OpenAI (or Azure OpenAI) API key |
| `MCP_SERVER_URL` | MCP server base URL for API route (e.g. `http://localhost:8000`) |
| `NEXT_PUBLIC_MCP_SERVER_URL` | Optional default MCP URL in the browser |
