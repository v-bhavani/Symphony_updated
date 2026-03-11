# Symphony Azure MCP Server

Python FastAPI server that exposes **MCP-compatible** tools for Azure (subscriptions, resource groups, resources, cost, policy, deploy). Uses Azure REST APIs and Azure SDK; authentication via service principal (env vars) or DefaultAzureCredential (`az login` / managed identity).

## Run locally (non-Docker)

```bash
cd mcp-server
python -m venv .venv
.venv\Scripts\activate   # Windows
# source .venv/bin/activate   # Linux/macOS
pip install -r requirements.txt
```

**Authentication (pick one):**

- **Service principal**: set `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`.
- **Azure CLI**: run `az login`; the server uses DefaultAzureCredential.

Optional: `AZURE_SUBSCRIPTION_ID` for default subscription. `LOG_LEVEL=INFO` (default) or `DEBUG`.

```bash
uvicorn main:app --reload --port 8000
```

- Health: http://localhost:8000/health  
- MCP JSON-RPC: `POST http://localhost:8000/mcp`

## Run with Docker

From repo root:

```bash
docker-compose up mcp-server
```

Or build and run only the server:

```bash
docker build -t symphony-mcp ./mcp-server
docker run -p 8000:8000 -e AZURE_TENANT_ID=... -e AZURE_CLIENT_ID=... -e AZURE_CLIENT_SECRET=... symphony-mcp
```

## MCP protocol

- **tools/list**: `POST /mcp` with `{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}`  
  Returns the list of tools with name, description, inputSchema.
- **tools/call**: `POST /mcp` with `{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"list_subscriptions","arguments":{}}}`  
  Returns `result.content[].text` (JSON string) or `result.isError: true` on failure.

## Tools

| Tool | Description |
|------|-------------|
| `list_subscriptions` | List subscriptions |
| `list_resource_groups` | List RGs in a subscription |
| `list_resources` | List resources (optional tag/RG filter) |
| `get_resource` | Get resource by ARM ID |
| `get_cost_by_tag` | Cost by subscription/timeframe (optional tag) |
| `create_resource_group` | Create/update RG (use `dry_run: true` to skip) |
| `deploy_bicep` | Deploy Bicep/ARM template (use `dry_run: true` to skip) |
| `list_policy_assignments` | List policy assignments |
| `get_policy_assignment` | Get one assignment |
| `list_policy_definitions` | List policy definitions |
| `assign_policy` | Assign policy (use `dry_run: true` to skip) |

## Example tool invocations (JSON payloads)

**List subscriptions:**
```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_subscriptions","arguments":{}}}
```

**List resources with tag filter:**
```json
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"list_resources","arguments":{"subscription_id":"<sub-id>","filter_by_tag_key":"env","filter_by_tag_value":"prod"}}}
```

**Get cost by tag:**
```json
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"get_cost_by_tag","arguments":{"subscription_id":"<sub-id>","tag_key":"env","tag_value":"prod","timeframe":"Last30Days"}}}
```

**Create resource group (dry run):**
```json
{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"create_resource_group","arguments":{"subscription_id":"<sub-id>","name":"rg-test","location":"eastus","dry_run":true}}}
```

**Deploy Bicep (dry run):**
```json
{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"deploy_bicep","arguments":{"subscription_id":"<sub-id>","resource_group":"rg-app","template_uri_or_path":"https://example.com/main.json","parameters":{"baseName":"myapp"},"dry_run":true}}}
```

## Register in clients

- **Cursor**: MCP settings → add HTTP server with URL `http://localhost:8000` (or your deployed URL). Use path `/mcp` for JSON-RPC if required.
- **GitHub Copilot**: Repo Settings → Copilot → MCP Configuration → add from `plugin/.mcp.json` (set `url` to your server).
- **Claude**: Configure MCP HTTP transport to point to this server’s `/mcp` endpoint.

## Safe-by-default

- Mutating tools (`create_resource_group`, `deploy_bicep`, `assign_policy`) accept `dry_run: true`; when true, no changes are made and a plan/message is returned.
- Always prefer read-only tools unless the user explicitly requests create/update/delete/deploy.
