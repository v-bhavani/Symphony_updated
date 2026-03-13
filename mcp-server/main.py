"""
MCP server over HTTP: JSON-RPC endpoints tools/list and tools/call.
Run: uvicorn main:app --reload --port 8000
"""
import os
import re
import json
import sys
import logging
from contextlib import asynccontextmanager

# Ensure server root is on path for auth and tools
_server_root = os.path.dirname(os.path.abspath(__file__))
if _server_root not in sys.path:
    sys.path.insert(0, _server_root)

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Any, Optional

from tools import resources as res_tools
from tools import cost as cost_tools
from tools import resource_groups as rg_tools
from tools import deploy as deploy_tools
from tools import policy as policy_tools
from tools import optimization as opt_tools
from tools import governance as gov_tools


def _load_skill_tool_descriptions() -> dict[str, str]:
    """
    Load tool descriptions from plugin skill markdown files.
    Expected format: a table under '## MCP tools' with tool names in backticks.
    """
    skills_dir = os.path.normpath(os.path.join(_server_root, "..", "plugin", "skills"))
    out: dict[str, str] = {}
    if not os.path.isdir(skills_dir):
        return out
    for skill_name in os.listdir(skills_dir):
        skill_path = os.path.join(skills_dir, skill_name, "SKILL.md")
        if not os.path.isfile(skill_path):
            continue
        try:
            with open(skill_path, "r", encoding="utf-8") as f:
                text = f.read()
        except Exception:
            continue

        # Parse markdown table rows like: | `tool_name` | Description |
        in_tools_section = False
        for line in text.splitlines():
            if line.strip().lower().startswith("## mcp tools"):
                in_tools_section = True
                continue
            if in_tools_section and line.strip().startswith("## "):
                break
            if not in_tools_section:
                continue
            m = re.match(r"^\|\s*`([^`]+)`\s*\|\s*(.+?)\s*\|\s*$", line.strip())
            if m:
                tool = m.group(1).strip()
                desc = m.group(2).strip()
                if tool and desc and tool.lower() != "tool":
                    out[tool] = desc
    return out


def _tool_catalog_for_llm() -> list[dict[str, Any]]:
    """Build a tool list for the LLM prompt: name, description, and JSON schema."""
    skill_desc = _load_skill_tool_descriptions()
    tools_for_prompt: list[dict[str, Any]] = []
    for t in TOOLS:
        name = t["name"]
        tools_for_prompt.append(
            {
                "name": name,
                "description": skill_desc.get(name, t.get("description", "")),
                "inputSchema": t.get("inputSchema", {}),
            }
        )
    return tools_for_prompt


def _is_uuid(s: str) -> bool:
    return bool(
        re.fullmatch(
            r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
            (s or "").strip(),
        )
    )


def _resolve_subscription_id_from_name(subscription_name: str) -> tuple[Optional[str], list[str]]:
    subs = HANDLERS["list_subscriptions"]()
    available = [s.get("displayName") for s in (subs or []) if s.get("displayName")]

    def _norm(x: str) -> str:
        return re.sub(r"\s+", " ", (x or "").strip().lower())

    target = _norm(subscription_name)
    for s in subs or []:
        if _norm(str(s.get("displayName", ""))) == target:
            return s.get("subscriptionId"), available
    return None, available


def _normalize_scope_with_subscription_id(scope: str, subscription_id: str) -> str:
    """
    If scope contains /subscriptions/<something>/..., ensure <something> is the resolved UUID.
    """
    if not scope:
        return scope
    s = scope.strip()
    m = re.search(r"^/subscriptions/([^/]+)(/.*)?$", s, re.IGNORECASE)
    if not m:
        return s
    current = m.group(1)
    rest = m.group(2) or ""
    if _is_uuid(current):
        return s
    return f"/subscriptions/{subscription_id}{rest}"


async def _llm_pick_tool(query: str) -> dict[str, Any]:
    """
    Ask OpenAI (or Azure OpenAI) to pick an MCP tool and arguments.
    Returns: {"tool": "<tool_name>", "arguments": { ... }}.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENAI_API_KEY")

    api_base = (os.environ.get("OPENAI_API_BASE") or "").strip().rstrip("/")
    api_version = (os.environ.get("OPENAI_API_VERSION") or "2024-02-15-preview").strip()
    model_or_deployment = (os.environ.get("OPENAI_MODEL") or "gpt-4o-mini").strip()

    tools_for_prompt = _tool_catalog_for_llm()

    system_prompt = (
        "You are an Azure operations assistant. You MUST select exactly one tool to call.\n"
        "Return ONLY valid JSON with keys: tool (string) and arguments (object).\n"
        "tool MUST be one of the provided tool names.\n"
        "arguments MUST conform to the tool's inputSchema. Use only the required fields when possible.\n"
        "IMPORTANT: subscription_id MUST be a UUID (xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx). If you only have a subscription name, set arguments.subscription_name and DO NOT set subscription_id.\n"
        "If user asks for 'top N' expensive services/resources, use group_by=ServiceName or ResourceId and set top_n=N.\n"
        "Do NOT call list_subscriptions unless the user is asking to list subscriptions OR you need it to resolve a subscription_name for another tool.\n"
        "Examples:\n"
        "- User: 'Show the top 5 most expensive services in Sandbox' -> {\"tool\":\"list_cost\",\"arguments\":{\"subscription_name\":\"Sandbox\",\"timeframe\":\"Last30Days\",\"group_by\":\"ServiceName\",\"top_n\":5}}\n"
        "- User: 'Show cost breakdown by resource in subscription Sandbox last 30 days' -> {\"tool\":\"list_cost\",\"arguments\":{\"subscription_name\":\"Sandbox\",\"timeframe\":\"Last30Days\",\"group_by\":\"ResourceId\"}}\n"
        "- User: 'Show spend for tag application=aks in subscription Sandbox' -> {\"tool\":\"get_cost_by_tag\",\"arguments\":{\"subscription_name\":\"Sandbox\",\"timeframe\":\"Last30Days\",\"tag_key\":\"application\",\"tag_value\":\"aks\"}}\n"
        "If you cannot choose a tool, return: {\"tool\": null, \"arguments\": {}}.\n"
    )

    user_payload = {
        "query": query,
        "tools": tools_for_prompt,
    }

    # Azure OpenAI if OPENAI_API_BASE is set (typical in .env.example).
    if api_base:
        url = f"{api_base}/openai/deployments/{model_or_deployment}/chat/completions?api-version={api_version}"
        headers = {"api-key": api_key, "Content-Type": "application/json"}
        body = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload)},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
    else:
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        body = {
            "model": model_or_deployment,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload)},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }

    logger.info("LLM tool selection request: base=%s model/deployment=%s", api_base or "openai", model_or_deployment)
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, headers=headers, json=body)
        resp.raise_for_status()
        data = resp.json()

    content = (((data.get("choices") or [])[0] or {}).get("message") or {}).get("content")
    if not content:
        return {"tool": None, "arguments": {}}
    try:
        parsed = json.loads(content)
    except Exception:
        # Some models may wrap JSON in text; last-resort extraction.
        m = re.search(r"\{[\s\S]*\}", str(content))
        if not m:
            return {"tool": None, "arguments": {}}
        parsed = json.loads(m.group(0))

    tool = parsed.get("tool")
    args = parsed.get("arguments") or {}
    if not isinstance(args, dict):
        args = {}
    return {"tool": tool, "arguments": args}

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO))
logger = logging.getLogger(__name__)

# Token-protected proxy: only used when calling /api/ai/azure
API_TOKEN = os.environ.get("MCP_API_TOKEN", "your-secret-token")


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
    scope: Optional[str] = None,
    group_by: Optional[str] = None,
    top_n: Optional[int] = None,
    **kwargs,
):
    return cost_tools.get_cost_by_tag(
        subscription_id,
        tag_key=tag_key,
        tag_value=tag_value,
        timeframe=timeframe,
        scope=scope,
        group_by=group_by,
        top_n=top_n,
    )


def _list_cost(
    subscription_id: str,
    timeframe: str = "Last30Days",
    scope: Optional[str] = None,
    group_by: Optional[str] = None,
    top_n: Optional[int] = None,
    **kwargs,
):
    return cost_tools.list_cost(
        subscription_id=subscription_id,
        timeframe=timeframe,
        scope=scope,
        group_by=group_by,
        top_n=top_n,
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


def _list_unattached_disks(subscription_id: str, **kwargs):
    return opt_tools.list_unattached_disks(subscription_id)


def _list_unused_public_ips(subscription_id: str, **kwargs):
    return opt_tools.list_unused_public_ips(subscription_id)


def _list_unused_nsg(subscription_id: str, **kwargs):
    return opt_tools.list_unused_nsg(subscription_id)


def _list_old_snapshots(subscription_id: str, older_than_days: int = 90, **kwargs):
    return opt_tools.list_old_snapshots(subscription_id, older_than_days=older_than_days)


def _list_idle_vms(subscription_id: str, **kwargs):
    return opt_tools.list_idle_vms(subscription_id)


def _get_azure_advisor_recommendations(subscription_id: str, **kwargs):
    return opt_tools.get_azure_advisor_recommendations(subscription_id)


def _list_non_compliant_policies(subscription_id: str, **kwargs):
    return gov_tools.list_non_compliant_policies(subscription_id)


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
        "name": "list_cost",
        "description": "Get Azure Cost Management data for a scope (subscription or resource group) without tag filtering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "scope": {"type": "string", "description": "Optional ARM scope, e.g. /subscriptions/<id>/resourceGroups/<rg>"},
                "timeframe": {"type": "string", "enum": ["Last7Days", "Last30Days", "ThisMonth"], "default": "Last30Days"},
                "group_by": {"type": "string", "enum": ["ResourceId", "ServiceName", "Tag"], "default": "ResourceId"},
                "top_n": {"type": "integer", "description": "Optional: return top N items by cost for the selected group_by"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "get_cost_by_tag",
        "description": "Get Azure Cost Management data for a subscription, optionally filtered by tag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "scope": {"type": "string", "description": "Optional ARM scope, e.g. /subscriptions/<id>/resourceGroups/<rg>"},
                "tag_key": {"type": "string"},
                "tag_value": {"type": "string"},
                "timeframe": {"type": "string", "enum": ["Last7Days", "Last30Days", "ThisMonth"], "default": "Last30Days"},
                "group_by": {"type": "string", "enum": ["ResourceId", "ServiceName", "Tag"], "default": "ResourceId"},
                "top_n": {"type": "integer", "description": "Optional: return top N items by cost for the selected group_by"},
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
    {
        "name": "list_unattached_disks",
        "description": "List managed disks that are not attached to any VM.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "list_unused_public_ips",
        "description": "List public IP addresses that are not associated with any NIC or load balancer.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "list_unused_nsg",
        "description": "List Network Security Groups (NSGs) that are not associated with any NIC or subnet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "list_old_snapshots",
        "description": "List VM snapshots older than a number of days (default 90).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
                "older_than_days": {"type": "integer", "default": 90},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "list_idle_vms",
        "description": "List virtual machines that appear idle (deallocated or stopped).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "get_azure_advisor_recommendations",
        "description": "Get Azure Advisor recommendations grouped by category (Cost, Security, Reliability).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
            },
            "required": ["subscription_id"],
        },
    },
    {
        "name": "list_non_compliant_policies",
        "description": "Summarize non-compliant policy assignments for a subscription using Policy Insights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription_id": {"type": "string"},
            },
            "required": ["subscription_id"],
        },
    },
]

HANDLERS = {
    "list_subscriptions": _list_subscriptions,
    "list_resource_groups": _list_resource_groups,
    "list_resources": _list_resources,
    "get_resource": _get_resource,
    "list_cost": _list_cost,
    "get_cost_by_tag": _get_cost_by_tag,
    "create_resource_group": _create_resource_group,
    "deploy_bicep": _deploy_bicep,
    "list_policy_assignments": _list_policy_assignments,
    "get_policy_assignment": _get_policy_assignment,
    "list_policy_definitions": _list_policy_definitions,
    "assign_policy": _assign_policy,
    "list_unattached_disks": _list_unattached_disks,
    "list_unused_public_ips": _list_unused_public_ips,
    "list_unused_nsg": _list_unused_nsg,
    "list_old_snapshots": _list_old_snapshots,
    "list_idle_vms": _list_idle_vms,
    "get_azure_advisor_recommendations": _get_azure_advisor_recommendations,
    "list_non_compliant_policies": _list_non_compliant_policies,
}


def _extract_subscription_id(query: str) -> Optional[str]:
    """Extract subscription UUID from query if present."""
    m = re.search(
        r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",
        query,
    )
    return m.group(0) if m else None


def _extract_subscription_name(query: str) -> Optional[str]:
    """
    Extract subscription name from query when written like:
      - "subscription Sandbox"
      - "in subscription Sandbox"
      - "subscription \"Sandbox\""
    Captures everything after the word subscription up to punctuation/end.
    """
    m = re.search(
        r"(?:^|\b)\s*(?:in\s+)?subscription\s+(.+?)\s*(?:[.,;:]|$)",
        query,
        re.IGNORECASE,
    )
    if not m:
        return None
    name = m.group(1).strip()
    if (name.startswith('"') and name.endswith('"')) or (
        name.startswith("'") and name.endswith("'")
    ):
        name = name[1:-1].strip()
    # If the extracted token is actually a UUID, treat as ID not name.
    if _extract_subscription_id(name):
        return None
    return name or None


def _extract_resource_id(query: str) -> Optional[str]:
    """Extract ARM resource ID from query if present (path starting with /subscriptions/)."""
    m = re.search(r"(/subscriptions/[^\s\"']+)", query)
    return m.group(1).strip() if m else None


def _extract_resource_group_name(query: str) -> Optional[str]:
    # patterns:
    # - "resource group <name>"
    # - "<name> resource group" / "<name> resources group"
    # - "in <name> resource group"
    m = re.search(r"\bin\s+([a-zA-Z0-9._-]+)\s+resource(?:s)?\s+group\b", query, re.IGNORECASE)
    if not m:
        m = re.search(r"\b([a-zA-Z0-9._-]+)\s+resource(?:s)?\s+group\b", query, re.IGNORECASE)
    if not m:
        m = re.search(r"\bresource(?:s)?\s+group\s+([a-zA-Z0-9._-]+)\b", query, re.IGNORECASE)
    if not m:
        m = re.search(r"\brg\s+([a-zA-Z0-9._-]+)\b", query, re.IGNORECASE)
    return m.group(1).strip() if m else None


def _extract_tag_filter(query: str) -> tuple[Optional[str], Optional[str]]:
    # e.g. "tag application=aks" or "tag application = aks"
    m = re.search(r"\btag\s+([a-zA-Z0-9._-]+)\s*=\s*([a-zA-Z0-9._-]+)\b", query, re.IGNORECASE)
    if not m:
        return None, None
    return m.group(1).strip(), m.group(2).strip()


def _extract_timeframe(query: str) -> str:
    q = query.lower()
    if re.search(r"\blast\s+7\s+days\b", q) or re.search(r"\blast\s+week\b", q):
        return "Last7Days"
    if re.search(r"\blast\s+30\s+days\b", q):
        return "Last30Days"
    if "this month" in q:
        return "ThisMonth"
    return "Last30Days"


def _extract_group_by(query: str) -> Optional[str]:
    q = query.lower()
    if "breakdown by resource" in q or "breakdown per resource" in q:
        return "ResourceId"
    if "breakdown by service" in q:
        return "ServiceName"
    if "breakdown by tag" in q:
        return "Tag"
    return None


def _route_chat_query(query: str) -> tuple[Optional[str], dict]:
    """
    Determine which tool to call and with what arguments.
    Returns (tool_name, arguments) or (None, {}) if no match.
    Order: more specific patterns first.
    """
    q = query.strip().lower()
    sub_id = _extract_subscription_id(query)
    resource_id = _extract_resource_id(query)

    # cost by tag → get_cost_by_tag
    if "cost by tag" in q:
        if sub_id:
            return "get_cost_by_tag", {"subscription_id": sub_id}
        return "get_cost_by_tag", {}

    # policy definition → list_policy_definitions
    if "policy definition" in q:
        if sub_id:
            return "list_policy_definitions", {"subscription_id": sub_id}
        return "list_policy_definitions", {}

    # policy assignment / policy → list_policy_assignments
    if "policy assignment" in q or ("policy" in q and "definition" not in q):
        if sub_id:
            return "list_policy_assignments", {"subscription_id": sub_id}
        return "list_policy_assignments", {}

    # resource group → list_resource_groups
    if "resource group" in q:
        if sub_id:
            return "list_resource_groups", {"subscription_id": sub_id}
        return "list_resource_groups", {}

    # cost / spend / finops → get_cost_by_tag (no list_cost in codebase)
    if any(kw in q for kw in ("cost", "spend", "finops")):
        tag_key, tag_value = _extract_tag_filter(query)
        timeframe = _extract_timeframe(query)
        group_by = _extract_group_by(query)
        rg_name = _extract_resource_group_name(query)
        args: dict[str, Any] = {"timeframe": timeframe}
        if group_by:
            args["group_by"] = group_by
        if rg_name and sub_id:
            args["scope"] = f"/subscriptions/{sub_id}/resourceGroups/{rg_name}"
        if sub_id:
            args["subscription_id"] = sub_id
        if tag_key and tag_value:
            args["tag_key"] = tag_key
            args["tag_value"] = tag_value
            return "get_cost_by_tag", args
        return "list_cost", args

    # resource details / get resource / show resource → get_resource
    if any(phrase in q for phrase in ("resource details", "get resource", "show resource", "details of resource")):
        if sub_id and resource_id:
            return "get_resource", {"subscription_id": sub_id, "resource_id": resource_id}
        if sub_id:
            return "get_resource", {"subscription_id": sub_id}  # may fail without resource_id

    # list resources / resources in → list_resources
    if "resource" in q and "resource group" not in q and "details" not in q and "get " not in q and "show " not in q:
        if sub_id:
            return "list_resources", {"subscription_id": sub_id}
        return "list_resources", {}

    # list subscriptions / subscriptions / show subscriptions
    if re.search(r"\b(list|show|get|what|my)\s+subscriptions?\b", q) or re.search(r"\bsubscriptions\b", q):
        return "list_subscriptions", {}

    return None, {}


class ChatRequest(BaseModel):
    query: str


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/chat")
async def chat(body: ChatRequest):
    """Use an LLM to pick a tool + args, execute, and return JSON."""
    query = (body.query or "").strip()
    if not query:
        return {"message": "Missing query", "available_tools": [t["name"] for t in TOOLS]}

    decision = await _llm_pick_tool(query)
    tool_name = decision.get("tool")
    arguments = decision.get("arguments") or {}
    if not isinstance(arguments, dict):
        arguments = {}

    logger.info("LLM selected tool=%s arguments=%s", tool_name, arguments)

    # Guardrail: if the model returns list_subscriptions for a non-subscription-listing question, use a lightweight fallback.
    if tool_name == "list_subscriptions":
        ql = query.lower()
        asking_to_list_subs = bool(re.search(r"\b(list|show|get)\s+subscriptions?\b", ql)) or ql.strip() in ("subscriptions", "list subscriptions")
        if not asking_to_list_subs:
            # Prefer cost/resources/policy tools when query indicates them.
            tag_key, tag_value = _extract_tag_filter(query)
            rg = _extract_resource_group_name(query)
            tf = _extract_timeframe(query)
            gb = _extract_group_by(query)
            sub_name = _extract_subscription_name(query)
            if any(k in ql for k in ("cost", "spend", "finops", "expensive", "costliest", "highest")):
                tool_name = "get_cost_by_tag" if (tag_key and tag_value) else "list_cost"
                arguments = {k: v for k, v in (("timeframe", tf), ("group_by", gb), ("tag_key", tag_key), ("tag_value", tag_value)) if v}
                if sub_name:
                    arguments["subscription_name"] = sub_name
                if rg:
                    arguments["_resource_group_name"] = rg
            elif "policy" in ql:
                tool_name = "list_policy_definitions" if "definition" in ql else "list_policy_assignments"
                arguments = {}
                if sub_name:
                    arguments["subscription_name"] = sub_name
                if rg:
                    arguments["resource_group"] = rg
            elif "resource group" in ql or "resources" in ql or "resource" in ql:
                tool_name = "list_resources" if "resource" in ql else "list_resource_groups"
                arguments = {}
                if sub_name:
                    arguments["subscription_name"] = sub_name
                if rg:
                    arguments["resource_group"] = rg

    if not tool_name or tool_name not in HANDLERS:
        return {
            "message": "No matching tool found",
            "available_tools": [t["name"] for t in TOOLS],
        }

    # Basic enrichment for common phrases when the LLM misses them
    # - resource group
    if tool_name in ("list_resources", "list_policy_assignments", "list_resource_groups"):
        rg_extracted = _extract_resource_group_name(query)
        rg_current = arguments.get("resource_group")
        bad_rg = isinstance(rg_current, str) and rg_current.strip().lower() in ("in", "subscription", "resource", "group", "rg")
        if (not rg_current or bad_rg) and rg_extracted:
            arguments["resource_group"] = rg_extracted
    if tool_name in ("list_cost", "get_cost_by_tag") and not arguments.get("scope"):
        rg = _extract_resource_group_name(query)
        if rg:
            # scope will be built after subscription resolution
            arguments["_resource_group_name"] = rg  # internal

    # Resolve subscription name to id (and also fix invalid subscription_id that is actually a name)
    resolved_subscription_name: Optional[str] = None

    required: list[str] = []
    for t in TOOLS:
        if t["name"] == tool_name:
            required = t.get("inputSchema", {}).get("required", [])
            break

    # If model provided subscription_id but it's not a UUID, treat it as a name.
    if isinstance(arguments.get("subscription_id"), str) and arguments.get("subscription_id") and not _is_uuid(arguments["subscription_id"]):
        arguments["subscription_name"] = arguments.get("subscription_name") or arguments["subscription_id"]
        arguments.pop("subscription_id", None)

    if "subscription_id" in required and not arguments.get("subscription_id"):
        sub_name = None
        if isinstance(arguments.get("subscription_name"), str):
            sub_name = arguments.get("subscription_name").strip()
        if not sub_name:
            sub_name = _extract_subscription_name(query)

        if sub_name:
            sub_id, available = _resolve_subscription_id_from_name(sub_name)
            if not sub_id:
                return {"message": f"Subscription '{sub_name}' not found", "available_subscriptions": available}
            arguments["subscription_id"] = sub_id
            resolved_subscription_name = sub_name

    # Build cost scope from resource group after subscription_id is known
    if tool_name in ("list_cost", "get_cost_by_tag") and arguments.get("subscription_id"):
        # Fix/normalize scope if model provided a non-UUID subscription segment
        if isinstance(arguments.get("scope"), str) and arguments.get("scope"):
            arguments["scope"] = _normalize_scope_with_subscription_id(
                arguments["scope"], arguments["subscription_id"]
            )
        # Build scope from RG if needed
        if not arguments.get("scope"):
            rg = arguments.pop("_resource_group_name", None) or _extract_resource_group_name(query)
            if rg:
                arguments["scope"] = f"/subscriptions/{arguments['subscription_id']}/resourceGroups/{rg}"

    # top_n heuristic (if user says top 5)
    if tool_name in ("list_cost", "get_cost_by_tag") and not arguments.get("top_n"):
        m = re.search(r"\btop\s+(\d+)\b", query, re.IGNORECASE)
        if m:
            try:
                arguments["top_n"] = int(m.group(1))
            except Exception:
                pass

    # expensive services heuristic → group_by ServiceName if not set
    if tool_name in ("list_cost", "get_cost_by_tag") and not arguments.get("group_by"):
        if re.search(r"\b(service|services)\b", query, re.IGNORECASE) and re.search(r"\b(expensive|costliest|highest)\b", query, re.IGNORECASE):
            arguments["group_by"] = "ServiceName"

    missing = [k for k in required if not arguments.get(k)]
    if missing:
        return {
            "message": f"Missing required argument(s) for {tool_name}: {', '.join(missing)}",
            "tool": tool_name,
            "required": required,
            "available_tools": [t["name"] for t in TOOLS],
            "arguments": arguments,
        }

    try:
        result = HANDLERS[tool_name](**arguments)

        # Standardize FinOps responses for cost tools
        if tool_name in ("list_cost", "get_cost_by_tag") and isinstance(result, dict):
            currency = result.get("currency") or "USD"
            total_cost = result.get("totalCost")
            total_cost_inr = result.get("totalCostINR")
            group_by = result.get("groupBy") or arguments.get("group_by") or "ResourceId"
            breakdown = result.get("breakdown") or []

            payload: dict[str, Any] = {
                "tool": tool_name,
                "subscription": resolved_subscription_name or arguments.get("subscription_id"),
                "timeframe": result.get("timeframe") or arguments.get("timeframe"),
                "currency": currency,
                "totalCost": total_cost,
            }
            if total_cost_inr is not None:
                payload["totalCostINR"] = total_cost_inr

            # Map breakdown into serviceCosts or topResources based on grouping.
            if group_by == "ServiceName" and breakdown:
                payload["serviceCosts"] = [
                    {"service": item.get("name"), "cost": item.get("cost")}
                    for item in breakdown
                ]
            elif group_by == "ResourceId" and breakdown:
                top_resources = []
                for item in breakdown:
                    rid = str(item.get("name") or "")
                    parts = rid.split("/")
                    rg = None
                    name = None
                    if len(parts) > 4:
                        # ARM id: /subscriptions/<id>/resourceGroups/<rg>/providers/...
                        try:
                            rg = parts[4]
                        except Exception:
                            rg = None
                    if parts:
                        name = parts[-1] or rid
                    top_resources.append(
                        {
                            "resource": name or rid,
                            "resourceId": rid,
                            "resourceGroup": rg,
                            "cost": item.get("cost"),
                        }
                    )
                payload["topResources"] = top_resources

            return payload

        # Default: non-cost tools
        payload: dict[str, Any] = {"tool": tool_name, "result": result}
        if resolved_subscription_name:
            payload["subscription"] = resolved_subscription_name
        return payload
    except Exception as e:
        logger.exception("Tool %s failed", tool_name)
        return {"tool": tool_name, "error": str(e), "result": None}


MCP_SERVER = os.environ.get("MCP_SERVER_URL", "http://localhost:8000")


@app.post("/api/ai/azure")
async def azure_ai(query: dict, x_api_token: str = Header(..., alias="x-api-token")):
    if x_api_token != API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid API token")
    q = query.get("query")
    if q is None:
        raise HTTPException(status_code=400, detail="Missing 'query' in body")
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{MCP_SERVER}/chat",
            json={"query": q},
            timeout=30.0,
        )
    response.raise_for_status()
    return response.json()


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
