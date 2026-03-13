"""Optimization tools: unused resources and Azure Advisor recommendations."""
from typing import Any, List
import logging

import httpx

from auth import get_credential

logger = logging.getLogger(__name__)


def _get_token() -> str:
    cred = get_credential()
    access = cred.get_token("https://management.azure.com/.default")
    return access.token


def _resource_graph_query(subscription_id: str, query: str) -> List[dict[str, Any]]:
    """Run an Azure Resource Graph query for a single subscription."""
    token = _get_token()
    url = "https://management.azure.com/providers/Microsoft.ResourceGraph/resources?api-version=2021-03-01"
    body = {
        "subscriptions": [subscription_id],
        "query": query,
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    with httpx.Client() as client:
        r = client.post(url, json=body, headers=headers, timeout=30.0)
        r.raise_for_status()
        data = r.json()
    return data.get("data", []) or []


def list_unattached_disks(subscription_id: str) -> List[dict[str, Any]]:
    """
    Disks that are not attached to any VM.
    Based on Resource Graph: microsoft.compute/disks with diskState == 'Unattached'.
    """
    query = """
resources
| where type =~ 'microsoft.compute/disks'
| where tostring(properties.diskState) =~ 'Unattached'
| project name, resourceGroup, location, osType=tostring(properties.osType), sizeGB=todouble(properties.diskSizeGB)
"""
    rows = _resource_graph_query(subscription_id, query)
    return [
        {
            "name": r.get("name"),
            "resourceGroup": r.get("resourceGroup"),
            "location": r.get("location"),
            "osType": r.get("osType"),
            "sizeGB": r.get("sizeGB"),
        }
        for r in rows
    ]


def list_unused_public_ips(subscription_id: str) -> List[dict[str, Any]]:
    """
    Public IPs that are not associated with any NIC or load balancer.
    """
    query = """
resources
| where type =~ 'microsoft.network/publicipaddresses'
| where isnull(properties.ipConfiguration.id)
| project name, resourceGroup, location, ipAddress=tostring(properties.ipAddress), sku=tostring(sku.name)
"""
    rows = _resource_graph_query(subscription_id, query)
    return [
        {
            "name": r.get("name"),
            "resourceGroup": r.get("resourceGroup"),
            "location": r.get("location"),
            "ipAddress": r.get("ipAddress"),
            "sku": r.get("sku"),
        }
        for r in rows
    ]


def list_unused_nsg(subscription_id: str) -> List[dict[str, Any]]:
    """
    Network Security Groups not associated with any subnet or NIC.
    """
    query = """
resources
| where type =~ 'microsoft.network/networksecuritygroups'
| extend nicsCount = array_length(properties.networkInterfaces), subnetsCount = array_length(properties.subnets)
| where (nicsCount == 0 or isnull(nicsCount)) and (subnetsCount == 0 or isnull(subnetsCount))
| project name, resourceGroup, location
"""
    rows = _resource_graph_query(subscription_id, query)
    return [
        {
            "name": r.get("name"),
            "resourceGroup": r.get("resourceGroup"),
            "location": r.get("location"),
        }
        for r in rows
    ]


def list_old_snapshots(subscription_id: str, older_than_days: int = 90) -> List[dict[str, Any]]:
    """
    Snapshots older than N days (default 90).
    """
    query = f"""
resources
| where type =~ 'microsoft.compute/snapshots'
| extend timeCreated = todatetime(properties.timeCreated)
| where timeCreated < ago({older_than_days}d)
| project name, resourceGroup, location, timeCreated, sizeGB=todouble(properties.diskSizeGB)
"""
    rows = _resource_graph_query(subscription_id, query)
    return [
        {
            "name": r.get("name"),
            "resourceGroup": r.get("resourceGroup"),
            "location": r.get("location"),
            "timeCreated": r.get("timeCreated"),
            "sizeGB": r.get("sizeGB"),
        }
        for r in rows
    ]


def list_idle_vms(subscription_id: str) -> List[dict[str, Any]]:
    """
    Heuristic for idle VMs: deallocated or stopped.
    (Requires that VM power state is available via Resource Graph.)
    """
    query = """
resources
| where type =~ 'microsoft.compute/virtualmachines'
| extend powerState = tostring(properties.extended.instanceView.powerState.code)
| where powerState has 'deallocated' or powerState has 'stopped'
| project name, resourceGroup, location, powerState
"""
    rows = _resource_graph_query(subscription_id, query)
    return [
        {
            "name": r.get("name"),
            "resourceGroup": r.get("resourceGroup"),
            "location": r.get("location"),
            "powerState": r.get("powerState"),
        }
        for r in rows
    ]


def get_azure_advisor_recommendations(subscription_id: str) -> dict[str, list[dict[str, Any]]]:
    """
    Fetch Azure Advisor recommendations and group them by category.
    Categories of interest: Cost, Security, Reliability.
    """
    token = _get_token()
    url = (
        f"https://management.azure.com/subscriptions/{subscription_id}"
        "/providers/Microsoft.Advisor/recommendations?api-version=2023-01-01"
    )
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client() as client:
        r = client.get(url, headers=headers, timeout=30.0)
        r.raise_for_status()
        data = r.json()

    buckets: dict[str, list[dict[str, Any]]] = {
        "cost": [],
        "security": [],
        "reliability": [],
    }
    for item in data.get("value", []):
        props = item.get("properties", {}) or {}
        category = (props.get("category") or "").lower()
        rec = {
            "id": item.get("id"),
            "name": item.get("name"),
            "category": props.get("category"),
            "impact": props.get("impact"),
            "shortDescription": (props.get("shortDescription") or {}).get("text"),
            "resourceId": props.get("resourceId"),
            "risk": props.get("risk"),
        }
        if category == "cost":
            buckets["cost"].append(rec)
        elif category == "security":
            buckets["security"].append(rec)
        elif category == "reliability":
            buckets["reliability"].append(rec)

    return buckets

