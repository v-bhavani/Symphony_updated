# Symphony – Azure Management Agent Backend

Agent backend for Azure: **Agent Skills** (GitHub Copilot–style layout) + **MCP server** (Python) + **Web UI** (Next.js) for testing Azure agents before integrating into the Symphony platform.

## Repo structure (aligned with [GitHub Copilot for Azure](https://github.com/microsoft/github-copilot-for-azure))

```
symphony/
├── README.md                 # This file
├── .env.example              # Env template (GPT key, MCP URL, Azure creds)
├── .gitignore
├── docker-compose.yml        # Frontend + MCP server for local testing
├── plugin/                   # Agent plugin (skills + MCP registry)
│   ├── .mcp.json             # MCP server registry for Copilot/Cursor/Claude
│   ├── README.md             # Plugin setup and tool list
│   └── skills/               # Agent skills (SKILL.md + examples/ + scripts/)
│       ├── azure-infra-management/
│       ├── azure-finops/
│       └── azure-governance-security/
├── mcp-server/               # Python FastAPI MCP server (Azure tools)
│   ├── README.md
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── main.py
│   ├── auth.py
│   └── tools/                # Tool implementations
└── web-ui/                   # Next.js chat UI for testing agents
    ├── README.md
    ├── package.json
    ├── app/
    │   ├── layout.tsx
    │   ├── page.tsx
    │   └── api/chat/route.ts
    └── ...
```

## Clone and run on another PC

```bash
git clone <your-repo-url> symphony
cd symphony
```

Then follow **Quick start** below. Copy `.env.example` to `.env` (and `.env.local` in `web-ui/` if needed) and set your API keys and Azure credentials. Never commit `.env` or `.env.local` (they are in `.gitignore`).

## Quick start

### 1. Run locally (non-Docker)

**MCP server (Python):**
```bash
cd mcp-server
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt
# Set AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET (or use az login)
uvicorn main:app --reload --port 8000
```

**Web UI (Next.js):**
```bash
cd web-ui
cp .env.example .env.local
# Edit .env.local: OPENAI_API_KEY, NEXT_PUBLIC_MCP_SERVER_URL=http://localhost:8000
npm install && npm run dev
```

Open http://localhost:3000, set GPT API key and MCP URL, then chat.

### 2. Run with Docker

```bash
cp .env.example .env
# Edit .env with your keys
docker-compose up --build
```

- Web UI: http://localhost:3000  
- MCP server: http://localhost:8000  

### 3. Register MCP server in a client

- **Cursor**: Add to Cursor MCP settings; use `type: "http"` and your server URL.
- **GitHub Copilot**: Settings → Copilot → coding agent → MCP Configuration; add the JSON from `plugin/.mcp.json` (adjust URL if using HTTP).
- **Claude**: Use Claude Code / API MCP config; point to this server’s URL.

See `plugin/README.md` and `mcp-server/README.md` for details.

## Safe-by-default behavior

- **Read-only by default**: Prefer `list_*` and `get_*` tools unless the user explicitly asks for changes.
- **Dry-run**: Mutating tools (`create_resource_group`, `deploy_bicep`, etc.) accept `dry_run: true`; when true, no changes are made and a plan/summary is returned.
- **Confirmation**: The Web UI has a “Dry run” toggle; when off, the agent can call mutating tools—use in dev/test first.

## License

MIT
