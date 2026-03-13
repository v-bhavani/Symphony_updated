# REST API Reference — Symphony Azure MCP Server

Base URL: `http://localhost:8000` (or set `MCP_SERVER_URL` when using the proxy from another host.)

For runnable requests in the editor, use **`rest-api-calls.http`** with the REST Client extension.

---

## Health & Chat

### GET /health
Health check.

```bash
curl -X GET http://localhost:8000/health
```

### POST /chat
Simple chat; returns tools summary and echoes the query. Body: `{"query": "string"}`.

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d "{\"query\": \"What Azure tools are available?\"}"
```

### POST /api/ai/azure
Token-protected proxy; forwards body to `/chat`. Requires header `x-api-token`. Token from env `MCP_API_TOKEN` (default: `your-secret-token`).

```bash
curl -X POST http://localhost:8000/api/ai/azure \
  -H "Content-Type: application/json" \
  -H "x-api-token: your-secret-token" \
  -d "{\"query\": \"List my resource groups\"}"
```

---

## MCP JSON-RPC (POST /mcp)

All MCP calls use JSON-RPC 2.0: `method`, `params`, `id`. Content-Type: `application/json`.

### tools/list
List available tools (names, descriptions, input schemas).

```bash
curl -X POST http://localhost:8000/mcp \
  -H "Content-Type: application/json" \
  -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"tools/list\",\"params\":{}}"
```

### tools/call
Invoke a tool. `params` must include `name` and `arguments` (object).

| Tool | Required arguments | Optional |
|------|--------------------|----------|
| `list_subscriptions` | — | — |
| `list_resource_groups` | `subscription_id` | — |
| `list_resources` | `subscription_id` | `resource_group`, `filter_by_tag_key`, `filter_by_tag_value` |
| `get_resource` | `subscription_id`, `resource_id` | — |
| `get_cost_by_tag` | `subscription_id` | `tag_key`, `tag_value`, `timeframe` (Last30Days, ThisMonth) |
| `create_resource_group` | `subscription_id`, `name`, `location` | `dry_run` (default true), `tags` |
| `deploy_bicep` | `subscription_id`, `resource_group`, `template_uri_or_path` | `parameters`, `dry_run` (default true) |
| `list_policy_assignments` | `subscription_id` | `resource_group` |
| `get_policy_assignment` | `subscription_id`, `assignment_id` | — |
| `list_policy_definitions` | `subscription_id` | `filter_category` |
| `assign_policy` | `subscription_id`, `scope`, `policy_definition_id`, `assignment_name` | `display_name`, `parameters`, `dry_run` (default true) |

**Example — list subscriptions**

```bash
curl -X POST http://localhost:8000/mcp \
  -H "Content-Type: application/json" \
  -d "{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"tools/call\",\"params\":{\"name\":\"list_subscriptions\",\"arguments\":{}}}"
```

**Example — list resource groups**

```bash
curl -X POST http://localhost:8000/mcp \
  -H "Content-Type: application/json" \
  -d "{\"jsonrpc\":\"2.0\",\"id\":3,\"method\":\"tools/call\",\"params\":{\"name\":\"list_resource_groups\",\"arguments\":{\"subscription_id\":\"YOUR_SUBSCRIPTION_ID\"}}}"
```

**Example — get cost by tag**

```bash
curl -X POST http://localhost:8000/mcp \
  -H "Content-Type: application/json" \
  -d "{\"jsonrpc\":\"2.0\",\"id\":4,\"method\":\"tools/call\",\"params\":{\"name\":\"get_cost_by_tag\",\"arguments\":{\"subscription_id\":\"YOUR_SUBSCRIPTION_ID\",\"timeframe\":\"Last30Days\"}}}"
```

Replace `YOUR_SUBSCRIPTION_ID` (and any other placeholders) with real values. All runnable examples with placeholders are in **`rest-api-calls.http`**.
