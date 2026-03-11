"""
MCP server over HTTP: JSON-RPC endpoints tools/list and tools/call.
Run: uvicorn main:app --reload --port 8000
"""
import os
import sys
import logging
from contextlib import asynccontextmanager

# Ensure server root is on path for auth and tools
_server_root = os.path.dirname(os.path.abspath(__file__))
if _server_root not in sys.path:
    sys.path.insert(0, _server_root)

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from typing import Any, Optional

from tools import resources as res_tools
from tools import cost as cost_tools
from tools import resource_groups as rg_tools
from tools import deploy as deploy_tools
from tools import policy as policy_tools

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO))
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("MCP server starting")
    yield
    logger.info("MCP server shutting down")


app = FastAPI(title="Symphony Azure MCP Server", version="1.0.0", lifespan=lifespan)


# --- MCP tool registry (name -> handler) ---
def _list_subscriptions(**kwargs):
    return res_tools.list_subscriptions()


def _list_resource_groups(subscription_id: str, **kwargs):
    return res_tools.list_resource_groups(subscription_id)


def _list_resources(
    subscription_id: str,
    filter_by_tag_key: Optional[str] = None,
    filter_by_tag_value: Optional[str] = None,
    resource_group: Optional[str] = None,
    **kwargs,
):
    return res_tools.list_resources(
        subscription_id,
        filter_by_tag_key=filter_by_tag_key,
        filter_by_tag_value=filter_by_tag_value,
        resource_group=resource_group,
    )


def _get_resource(subscription_id: str, resource_id: str, **kwargs):
    return res_tools.get_resource(subscription_id, resource_id)


def _get_cost_by_tag(
    subscription_id: str,
    tag_key: Optional[str] = None,
    tag_value: Optional[str] = None,
    timeframe: str = "Last30Days",
    **kwargs,
):
    return cost_tools.get_cost_by_tag(
        subscription_id, tag_key, tag_value=tag_value, timeframe=timeframe
    )


def _create_resource_group(
    subscription_id: str,
    name: str,
    location: str,
    dry_run: bool = True,
    tags: Optional[dict] = None,
    **kwargs,
):
    return rg_tools.create_resource_group(
        subscription_id, name, location, dry_run=dry_run, tags=tags
    )


def _deploy_bicep(
    subscription_id: str,
    resource_group: str,
    template_uri_or_path: str,
    parameters: Optional[dict] = None,
    dry_run: bool = True,
    **kwargs,
):
    return deploy_tools.deploy_bicep(
        subscription_id,
        resource_group,
        template_uri_or_path,
        parameters=parameters,
        dry_run=dry_run,
    )


def _list_policy_assignments(
    subscription_id: str,
    resource_group: Optional[str] = None,
    **kwargs,
):
    return policy_tools.list_policy_assignments(
        subscription_id, resource_group=resource_group
    )


def _get_policy_assignment(subscription_id: str, assignment_id: str, **kwargs):
    return policy_tools.get_policy_assignment(subscription_id, assignment_id)


def _assign_policy(
    subscription_id: str,
    scope: str,
    policy_definition_id: str,
    assignment_name: str,
    display_name: Optional[str] = None,
    parameters: Optional[dict] = None,
    dry_run: bool = True,
    **kwargs,
):
    return policy_tools.assign_policy(
        subscription_id,
        scope,
        policy_definition_id,
        assignment_name,
        display_name=display_name,
        parameters=parameters,
        dry_run=dry_run,
    )


def _list_policy_definitions(
    subscription_id: str,
    filter_category: Optional[str] = None,
    **kwargs,
):
    return policy_tools.list_policy_definitions(
        subscription_id, filter_category=filter_category
    )


TOOLS = [
    {
        "name": "list_subscriptions",
        "description": "List Azure subscriptions the credential can access.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "list_resource_groups",
        "description": "List resource groups in a subscription.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string", "description": "Azure subscription ID"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "list_resources",
        "description": "List resources in a subscription; optional filter by tag or resource group.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "filter_by_tag_key": {"type": "string"},
                "filter_by_tag_value": {"type": "string"},
                "resource_group": {"type": "string"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "get_resource",
        "description": "Get full details of a resource by its ARM ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "resource_id": {"type": "string", "description": "Full ARM resource ID"},
            },
            "required": ["subscription_id", "resource_id"],
        },
    },
    {
        "name": "get_cost_by_tag",
        "description": "Get Azure Cost Management data for a subscription, optionally filtered by tag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "tag_key": {"type": "string"},
                "tag_value": {"type": "string"},
                "timeframe": {"type": "string", "enum": ["Last30Days", "ThisMonth"], "default": "Last30Days"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "create_resource_group",
        "description": "Create or update a resource group. Supports dry_run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "name": {"type": "string"},
                "location": {"type": "string"},
                "dry_run": {"type": "boolean", "default": True},
                "tags": {"type": "object"},
            },
            "required": ["subscription_id", "name", "location"],
        },
    },
    {
        "name": "deploy_bicep",
        "description": "Deploy a Bicep or ARM template to a resource group. Supports dry_run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "resource_group": {"type": "string"},
                "template_uri_or_path": {"type": "string"},
                "parameters": {"type": "object"},
                "dry_run": {"type": "boolean", "default": True},
            },
            "required": ["subscription_id", "resource_group", "template_uri_or_path"],
        },
    },
    {
        "name": "list_policy_assignments",
        "description": "List Azure Policy assignments at subscription or resource group scope.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "resource_group": {"type": "string"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "get_policy_assignment",
        "description": "Get a single policy assignment by ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "assignment_id": {"type": "string"},
            },
            "required": ["subscription_id", "assignment_id"],
        },
    },
    {
        "name": "list_policy_definitions",
        "description": "List policy definitions (built-in or custom). Optional filter by category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "filter_category": {"type": "string"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "assign_policy",
        "description": "Assign a policy to a scope. Supports dry_run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "scope": {"type": "string"},
                "policy_definition_id": {"type": "string"},
                "assignment_name": {"type": "string"},
                "display_name": {"type": "string"},
                "parameters": {"type": "object"},
                "dry_run": {"type": "boolean", "default": True},
            },
            "required": ["subscription_id", "scope", "policy_definition_id", "assignment_name"],
        },
    },
]

HANDLERS = {
    "list_subscriptions": _list_subscriptions,
    "list_resource_groups": _list_resource_groups,
    "list_resources": _list_resources,
    "get_resource": _get_resource,
    "get_cost_by_tag": _get_cost_by_tag,
    "create_resource_group": _create_resource_group,
    "deploy_bicep": _deploy_bicep,
    "list_policy_assignments": _list_policy_assignments,
    "get_policy_assignment": _get_policy_assignment,
    "list_policy_definitions": _list_policy_definitions,
    "assign_policy": _assign_policy,
}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/mcp")
async def mcp_json_rpc(request: Request):
    """JSON-RPC 2.0 endpoint: tools/list and tools/call."""
    body = await request.json()
    method = body.get("method")
    params = body.get("params") or {}
    req_id = body.get("id")

    if method == "tools/list":
        return JSONResponse(
            content={
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": [{"name": t["name"], "description": t["description"], "inputSchema": t["inputSchema"]} for t in TOOLS]},
            }
        )

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name not in HANDLERS:
            return JSONResponse(
                status_code=400,
                content={
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {name}"},
                },
            )
        try:
            result = HANDLERS[name](**arguments)
            import json
            try:
                text = json.dumps(result) if isinstance(result, (dict, list)) else str(result)
            except TypeError:
                text = str(result)
            return JSONResponse(
                content={
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": text}],
                        "isError": False,
                    },
                }
            )
        except Exception as e:
            logger.exception("Tool %s failed", name)
            return JSONResponse(
                content={
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": str(e)}],
                        "isError": True,
                    },
                }
            )

    return JSONResponse(
        status_code=400,
        content={
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        },
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
