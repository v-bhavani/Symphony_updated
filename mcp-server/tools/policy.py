"""List and assign Azure Policy (with dry_run for assign)."""
import logging
from typing import Any, Optional

from auth import get_credential

logger = logging.getLogger(__name__)


def list_policy_assignments(
    subscription_id: str,
    resource_group: Optional[str] = None,
) -> list[dict[str, Any]]:
    """List policy assignments at subscription or resource group scope."""
    import httpx
    cred = get_credential()
    token = cred.get_token("https://management.azure.com/.default").token
    if resource_group:
        scope = f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
    else:
        scope = f"/subscriptions/{subscription_id}"
    url = f"https://management.azure.com{scope}/providers/Microsoft.Authorization/policyAssignments?api-version=2022-06-01"
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client() as client:
        r = client.get(url, headers=headers, timeout=30.0)
        r.raise_for_status()
        data = r.json()
    out = []
    for item in data.get("value", []):
        out.append({
            "id": item.get("id"),
            "name": item.get("name"),
            "displayName": item.get("properties", {}).get("displayName"),
            "policyDefinitionId": item.get("properties", {}).get("policyDefinitionId"),
            "scope": item.get("properties", {}).get("scope"),
        })
    return out


def get_policy_assignment(subscription_id: str, assignment_id: str) -> dict[str, Any]:
    """Get a single policy assignment by full ID."""
    import httpx
    cred = get_credential()
    token = cred.get_token("https://management.azure.com/.default").token
    # assignment_id can be full ARM path
    if not assignment_id.startswith("/"):
        assignment_id = f"/subscriptions/{subscription_id}/providers/Microsoft.Authorization/policyAssignments/{assignment_id}"
    url = f"https://management.azure.com{assignment_id}?api-version=2022-06-01"
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client() as client:
        r = client.get(url, headers=headers, timeout=30.0)
        r.raise_for_status()
        item = r.json()
    return {
        "id": item.get("id"),
        "name": item.get("name"),
        "properties": item.get("properties", {}),
    }


def assign_policy(
    subscription_id: str,
    scope: str,
    policy_definition_id: str,
    assignment_name: str,
    display_name: Optional[str] = None,
    parameters: Optional[dict] = None,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Assign a policy to a scope. scope = subscription or full RG path."""
    if dry_run:
        return {
            "dry_run": True,
            "message": "Would assign policy (no changes).",
            "subscriptionId": subscription_id,
            "scope": scope,
            "policyDefinitionId": policy_definition_id,
            "assignmentName": assignment_name,
        }
    import httpx
    cred = get_credential()
    token = cred.get_token("https://management.azure.com/.default").token
    if not scope.startswith("/"):
        scope = f"/subscriptions/{subscription_id}"
    path = f"{scope}/providers/Microsoft.Authorization/policyAssignments/{assignment_name}"
    url = f"https://management.azure.com{path}?api-version=2022-06-01"
    body = {
        "properties": {
            "policyDefinitionId": policy_definition_id,
            "displayName": display_name or assignment_name,
        }
    }
    if parameters:
        body["properties"]["parameters"] = parameters
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    with httpx.Client() as client:
        r = client.put(url, json=body, headers=headers, timeout=30.0)
        r.raise_for_status()
        item = r.json()
    return {"id": item.get("id"), "name": item.get("name")}


def list_policy_definitions(subscription_id: str, filter_category: Optional[str] = None) -> list[dict[str, Any]]:
    """List policy definitions (built-in or in subscription). filter_category e.g. 'Tags'."""
    import httpx
    cred = get_credential()
    token = cred.get_token("https://management.azure.com/.default").token
    url = "https://management.azure.com/providers/Microsoft.Authorization/policyDefinitions?api-version=2022-06-01"
    if filter_category:
        url += f"&$filter=category eq '{filter_category}'"
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client() as client:
        r = client.get(url, headers=headers, timeout=30.0)
        r.raise_for_status()
        data = r.json()
    out = []
    for item in data.get("value", [])[:50]:
        out.append({
            "id": item.get("id"),
            "name": item.get("name"),
            "displayName": item.get("properties", {}).get("displayName"),
            "category": item.get("properties", {}).get("metadata", {}).get("category"),
        })
    return out
