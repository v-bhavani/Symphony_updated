"""List subscriptions, resource groups, resources; get resource details."""
import logging
from typing import Any, Optional

import httpx
from azure.mgmt.resource import ResourceManagementClient

from auth import get_credential

logger = logging.getLogger(__name__)


def list_subscriptions() -> list[dict[str, Any]]:
    """List subscriptions the credential can access (REST API)."""
    cred = get_credential()
    token = cred.get_token("https://management.azure.com/.default").token
    url = "https://management.azure.com/subscriptions?api-version=2022-12-01"
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client() as client:
        r = client.get(url, headers=headers, timeout=30.0)
        r.raise_for_status()
        data = r.json()
    out = []
    for item in data.get("value", []):
        out.append({
            "subscriptionId": item.get("subscriptionId"),
            "displayName": item.get("displayName"),
            "state": item.get("state"),
        })
    return out


def list_resource_groups(subscription_id: str) -> list[dict[str, Any]]:
    """List resource groups in a subscription."""
    cred = get_credential()
    client = ResourceManagementClient(cred, subscription_id)
    rgs = []
    for rg in client.resource_groups.list():
        rgs.append({
            "id": rg.id,
            "name": rg.name,
            "location": rg.location,
            "tags": rg.tags or {},
        })
    return rgs


def list_resources(
    subscription_id: str,
    filter_by_tag_key: Optional[str] = None,
    filter_by_tag_value: Optional[str] = None,
    resource_group: Optional[str] = None,
) -> list[dict[str, Any]]:
    """List resources; optional filter by tag and/or resource group."""
    cred = get_credential()
    client = ResourceManagementClient(cred, subscription_id)
    filter_expr = None
    if filter_by_tag_key and filter_by_tag_value:
        filter_expr = f"tagname eq '{filter_by_tag_key}' and tagvalue eq '{filter_by_tag_value}'"
    elif filter_by_tag_key:
        filter_expr = f"tagname eq '{filter_by_tag_key}'"
    resources = client.resources.list_by_resource_group(resource_group) if resource_group else client.resources.list(filter=filter_expr)
    out = []
    for r in resources:
        out.append({
            "id": r.id,
            "name": r.name,
            "type": r.type,
            "location": getattr(r, "location", None),
            "resourceGroup": r.id.split("/")[4] if "/resourceGroups/" in r.id else None,
            "tags": getattr(r, "tags", None) or {},
        })
    return out


def get_resource(subscription_id: str, resource_id: str) -> dict[str, Any]:
    """Get full details of a resource by ID."""
    cred = get_credential()
    client = ResourceManagementClient(cred, subscription_id)
    # resource_id is full ARM path
    res = client.resources.get_by_id(resource_id, "2022-09-01")
    return {
        "id": res.id,
        "name": res.name,
        "type": res.type,
        "location": getattr(res, "location", None),
        "properties": getattr(res, "properties", None),
        "tags": getattr(res, "tags", None) or {},
    }
