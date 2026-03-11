/**
 * MCP client: list tools and call a tool via JSON-RPC.
 */

const MCP_LIST = { jsonrpc: "2.0", id: 1, method: "tools/list", params: {} };

export type MCPTool = {
  name: string;
  description: string;
  inputSchema: { type: string; properties?: Record<string, unknown>; required?: string[] };
};

export async function listTools(baseUrl: string): Promise<MCPTool[]> {
  const url = baseUrl.replace(/\/$/, "") + "/mcp";
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(MCP_LIST),
  });
  if (!res.ok) throw new Error(`MCP list failed: ${res.status}`);
  const data = await res.json();
  if (data.error) throw new Error(data.error.message || "MCP list error");
  return (data.result?.tools ?? []) as MCPTool[];
}

export async function callTool(
  baseUrl: string,
  name: string,
  arguments_: Record<string, unknown>
): Promise<{ text: string; isError: boolean }> {
  const url = baseUrl.replace(/\/$/, "") + "/mcp";
  const body = {
    jsonrpc: "2.0",
    id: 2,
    method: "tools/call",
    params: { name, arguments: arguments_ },
  };
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`MCP call failed: ${res.status}`);
  const data = await res.json();
  if (data.error) {
    return { text: data.error.message || "Unknown error", isError: true };
  }
  const content = data.result?.content?.[0];
  const text = content?.text ?? JSON.stringify(data.result);
  const isError = data.result?.isError === true;
  return { text, isError };
}
